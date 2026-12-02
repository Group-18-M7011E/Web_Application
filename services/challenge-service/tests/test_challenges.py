import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.weeks import week_start


def this_monday() -> date:
    return week_start(datetime.now(timezone.utc).date())


class User:
    def __init__(self, user_id, token):
        self.id = user_id
        self.token = token


@pytest.fixture
def users(make_token, seed_profile, seed_friends):
    """alice is friends with bob and carol; dave is nobody's friend."""
    created = {}
    for name in ("alice", "bob", "carol", "dave"):
        user_id = str(uuid.uuid4())
        seed_profile(user_id, name.title())
        created[name] = User(user_id, make_token(sub=user_id, username=name, name=name.title()))
    seed_friends(created["alice"].id, created["bob"].id)
    seed_friends(created["alice"].id, created["carol"].id)
    return created


@pytest.fixture
def admin_token(make_token):
    return make_token(username="admin", roles=("user", "admin"))


@pytest.fixture
def create(client, auth_header):
    def _create(token, participant_ids, week=None, name="December push"):
        body = {"name": name, "week_start": (week or this_monday()).isoformat(), "participant_ids": participant_ids}
        return client.post("/api/challenges", json=body, headers=auth_header(token))

    return _create


@pytest.fixture
def log(client, auth_header):
    def _log(user, performed_at=None):
        body = {"type": "strength", "duration_min": 30}
        if performed_at is not None:
            body["performed_at"] = performed_at.isoformat()
        assert client.post("/api/workouts", json=body, headers=auth_header(user.token)).status_code == 201

    return _log


def leaderboard(client, auth_header, challenge_id, user):
    response = client.get(f"/api/challenges/{challenge_id}/leaderboard", headers=auth_header(user.token))
    assert response.status_code == 200
    return [(row["display_name"], row["workouts"], row["rank"]) for row in response.get_json()]


def test_create_with_friends_returns_201_and_includes_creator(users, create):
    response = create(users["alice"].token, [users["bob"].id, users["carol"].id])

    assert response.status_code == 201
    body = response.get_json()
    assert body["name"] == "December push"
    assert body["week_start"] == this_monday().isoformat()
    assert body["creator_id"] == users["alice"].id
    assert sorted(p["display_name"] for p in body["participants"]) == ["Alice", "Bob", "Carol"]


def test_create_with_non_friend_returns_422(users, create):
    assert create(users["alice"].token, [users["dave"].id]).status_code == 422


def test_create_with_week_start_not_monday_returns_422(users, create):
    tuesday = this_monday() + timedelta(days=8)

    assert create(users["alice"].token, [users["bob"].id], week=tuesday).status_code == 422


def test_create_for_past_week_returns_422(users, create):
    last_monday = this_monday() - timedelta(days=7)

    assert create(users["alice"].token, [users["bob"].id], week=last_monday).status_code == 422


def test_create_for_future_week_works(users, create):
    next_monday = this_monday() + timedelta(days=7)

    assert create(users["alice"].token, [users["bob"].id], week=next_monday).status_code == 201


def test_create_with_empty_name_returns_422(users, create):
    assert create(users["alice"].token, [users["bob"].id], name="").status_code == 422


def test_duplicate_and_own_participant_ids_are_ignored(users, create):
    alice, bob = users["alice"], users["bob"]

    body = create(alice.token, [bob.id, bob.id, alice.id]).get_json()

    assert sorted(p["user_id"] for p in body["participants"]) == sorted([alice.id, bob.id])


def test_list_shows_only_my_challenges(client, users, create, auth_header):
    create(users["alice"].token, [users["bob"].id], name="with bob")
    create(users["alice"].token, [users["carol"].id], name="with carol")

    response = client.get("/api/challenges", headers=auth_header(users["bob"].token))

    assert [c["name"] for c in response.get_json()] == ["with bob"]


def test_get_as_participant_returns_200(client, users, create, auth_header):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    assert client.get(f"/api/challenges/{challenge_id}", headers=auth_header(users["bob"].token)).status_code == 200


def test_get_as_non_participant_returns_403(client, users, create, auth_header):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    response = client.get(f"/api/challenges/{challenge_id}", headers=auth_header(users["carol"].token))

    assert response.status_code == 403


def test_get_unknown_challenge_returns_404(client, users, auth_header):
    assert client.get("/api/challenges/999", headers=auth_header(users["alice"].token)).status_code == 404


def test_admin_can_view_any_challenge(client, users, create, auth_header, admin_token):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    assert client.get(f"/api/challenges/{challenge_id}", headers=auth_header(admin_token)).status_code == 200


def test_leaderboard_counts_only_workouts_in_challenge_week(client, users, create, log, auth_header):
    alice, bob, carol = users["alice"], users["bob"], users["carol"]
    challenge_id = create(alice.token, [bob.id, carol.id]).get_json()["id"]
    log(alice)
    log(alice)
    log(bob)
    log(bob, performed_at=datetime.combine(this_monday() - timedelta(days=1), datetime.min.time(), timezone.utc))

    assert leaderboard(client, auth_header, challenge_id, alice) == [("Alice", 2, 1), ("Bob", 1, 2), ("Carol", 0, 3)]


def test_leaderboard_includes_participant_with_zero_workouts(client, users, create, auth_header):
    alice, bob = users["alice"], users["bob"]
    challenge_id = create(alice.token, [bob.id]).get_json()["id"]

    assert leaderboard(client, auth_header, challenge_id, bob) == [("Alice", 0, 1), ("Bob", 0, 1)]


def test_leaderboard_ties_share_a_rank(client, users, create, log, auth_header):
    alice, bob, carol = users["alice"], users["bob"], users["carol"]
    challenge_id = create(alice.token, [bob.id, carol.id]).get_json()["id"]
    log(alice)
    log(bob)

    assert leaderboard(client, auth_header, challenge_id, alice) == [("Alice", 1, 1), ("Bob", 1, 1), ("Carol", 0, 3)]


def test_leaderboard_shows_placeholder_without_profile(client, users, create, make_token, seed_friends, auth_header):
    # A friend whose user.upserted event has not arrived yet.
    stranger_id = str(uuid.uuid4())
    seed_friends(users["alice"].id, stranger_id)
    challenge_id = create(users["alice"].token, [stranger_id]).get_json()["id"]

    names = [name for name, _, _ in leaderboard(client, auth_header, challenge_id, users["alice"])]

    assert sorted(names) == ["Alice", "Unknown user"]


def test_leaderboard_as_non_participant_returns_403(client, users, create, auth_header):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    response = client.get(f"/api/challenges/{challenge_id}/leaderboard", headers=auth_header(users["dave"].token))

    assert response.status_code == 403


def test_delete_by_creator_returns_204(client, users, create, auth_header):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    response = client.delete(f"/api/challenges/{challenge_id}", headers=auth_header(users["alice"].token))

    assert response.status_code == 204
    assert client.get("/api/challenges", headers=auth_header(users["bob"].token)).get_json() == []


def test_delete_by_other_participant_returns_403(client, users, create, auth_header):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    assert client.delete(f"/api/challenges/{challenge_id}", headers=auth_header(users["bob"].token)).status_code == 403


def test_delete_by_admin_returns_204(client, users, create, auth_header, admin_token):
    challenge_id = create(users["alice"].token, [users["bob"].id]).get_json()["id"]

    assert client.delete(f"/api/challenges/{challenge_id}", headers=auth_header(admin_token)).status_code == 204


def test_delete_unknown_challenge_returns_404(client, users, auth_header):
    assert client.delete("/api/challenges/999", headers=auth_header(users["alice"].token)).status_code == 404


def test_challenges_without_token_return_401(client):
    assert client.get("/api/challenges").status_code == 401
    assert client.get("/api/challenges/1/leaderboard").status_code == 401
