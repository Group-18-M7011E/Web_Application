"""Challenge invitations: invited friends take part only after they accept."""
import uuid
from datetime import datetime, timezone

import pytest

from app.events import handle_event
from app.extensions import db
from app.models import ChallengeInvitation
from app.weeks import week_start


class User:
    def __init__(self, user_id, token):
        self.id = user_id
        self.token = token


@pytest.fixture
def users(make_token, seed_profile, seed_friends):
    """alice is friends with bob and carol."""
    created = {}
    for name in ("alice", "bob", "carol"):
        user_id = str(uuid.uuid4())
        seed_profile(user_id, name.title())
        created[name] = User(user_id, make_token(sub=user_id, username=name, name=name.title()))
    seed_friends(created["alice"].id, created["bob"].id)
    seed_friends(created["alice"].id, created["carol"].id)
    return created


@pytest.fixture
def challenge_id(client, auth_header, users):
    """alice creates a challenge for this week and invites bob."""
    body = {
        "name": "December push",
        "week_start": week_start(datetime.now(timezone.utc).date()).isoformat(),
        "participant_ids": [users["bob"].id],
    }
    response = client.post("/api/challenges", json=body, headers=auth_header(users["alice"].token))
    assert response.status_code == 201
    return response.get_json()["id"]


@pytest.fixture
def api(client, auth_header):
    def _api(method, path, user):
        return client.open(path, method=method, headers=auth_header(user.token))

    return _api


def leaderboard_names(api, challenge_id, user):
    return [row["display_name"] for row in api("GET", f"/api/challenges/{challenge_id}/leaderboard", user).get_json()]


def count_invitations(app):
    with app.app_context():
        return db.session.scalar(db.select(db.func.count()).select_from(ChallengeInvitation))


def test_invited_friend_does_not_take_part_before_accepting(api, users, challenge_id):
    assert api("GET", "/api/challenges", users["bob"]).get_json() == []
    assert leaderboard_names(api, challenge_id, users["alice"]) == ["Alice"]


def test_invitee_sees_pending_invitation(api, users, challenge_id):
    response = api("GET", "/api/challenges/invitations", users["bob"])

    assert response.status_code == 200
    [invitation] = response.get_json()
    assert invitation["challenge_id"] == challenge_id
    assert invitation["name"] == "December push"
    assert invitation["creator_name"] == "Alice"


def test_creator_sees_who_has_not_accepted_yet(api, users, challenge_id):
    body = api("GET", f"/api/challenges/{challenge_id}", users["alice"]).get_json()

    assert [p["display_name"] for p in body["invited"]] == ["Bob"]


def test_invitee_cannot_open_challenge_before_accepting(api, users, challenge_id):
    assert api("GET", f"/api/challenges/{challenge_id}", users["bob"]).status_code == 403


def test_accepting_makes_the_invitee_a_participant(api, users, challenge_id):
    response = api("POST", f"/api/challenges/{challenge_id}/invitation/accept", users["bob"])

    assert response.status_code == 200
    body = response.get_json()
    assert sorted(p["display_name"] for p in body["participants"]) == ["Alice", "Bob"]
    assert body["invited"] == []
    assert [c["id"] for c in api("GET", "/api/challenges", users["bob"]).get_json()] == [challenge_id]
    assert sorted(leaderboard_names(api, challenge_id, users["alice"])) == ["Alice", "Bob"]
    assert api("GET", "/api/challenges/invitations", users["bob"]).get_json() == []


def test_accepting_twice_returns_404(api, users, challenge_id):
    api("POST", f"/api/challenges/{challenge_id}/invitation/accept", users["bob"])

    assert api("POST", f"/api/challenges/{challenge_id}/invitation/accept", users["bob"]).status_code == 404


def test_accepting_without_invitation_returns_404(api, users, challenge_id):
    assert api("POST", f"/api/challenges/{challenge_id}/invitation/accept", users["carol"]).status_code == 404


def test_declining_removes_the_invitation(api, users, challenge_id):
    response = api("DELETE", f"/api/challenges/{challenge_id}/invitation", users["bob"])

    assert response.status_code == 204
    assert api("GET", "/api/challenges/invitations", users["bob"]).get_json() == []
    assert api("GET", f"/api/challenges/{challenge_id}", users["alice"]).get_json()["invited"] == []
    assert api("GET", "/api/challenges", users["bob"]).get_json() == []


def test_declining_without_invitation_returns_404(api, users, challenge_id):
    assert api("DELETE", f"/api/challenges/{challenge_id}/invitation", users["carol"]).status_code == 404


def test_deleting_the_challenge_deletes_its_invitations(app, api, users, challenge_id):
    assert api("DELETE", f"/api/challenges/{challenge_id}", users["alice"]).status_code == 204

    assert api("GET", "/api/challenges/invitations", users["bob"]).get_json() == []
    assert count_invitations(app) == 0


def test_user_deleted_event_removes_their_invitations(app, users, challenge_id):
    with app.app_context():
        handle_event("user.deleted", {"user_id": users["bob"].id})

    assert count_invitations(app) == 0


def test_friendship_removed_event_removes_pending_invitations_between_the_two(app, api, users, challenge_id):
    with app.app_context():
        handle_event("friendship.removed", {"user_a": users["bob"].id, "user_b": users["alice"].id})

    assert count_invitations(app) == 0
    assert api("POST", f"/api/challenges/{challenge_id}/invitation/accept", users["bob"]).status_code == 404


def test_invitation_endpoints_require_token(client, challenge_id):
    assert client.get("/api/challenges/invitations").status_code == 401
    assert client.post(f"/api/challenges/{challenge_id}/invitation/accept").status_code == 401
    assert client.delete(f"/api/challenges/{challenge_id}/invitation").status_code == 401
