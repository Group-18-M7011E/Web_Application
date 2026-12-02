import json
import uuid
from datetime import datetime, timezone

import pytest

from app import worker
from app.events import handle_event
from app.extensions import db
from app.models import Challenge, ChallengeParticipant, FriendshipCopy, UserProfile, Workout, are_friends
from app.weeks import week_start


def ids():
    return str(uuid.uuid4())


def count(app, model, *conditions):
    with app.app_context():
        return db.session.scalar(db.select(db.func.count()).select_from(model).where(*conditions))


def handle(app, routing_key, payload):
    with app.app_context():
        handle_event(routing_key, payload)


def test_user_upserted_creates_profile(app):
    user_id = ids()

    handle(app, "user.upserted", {"user_id": user_id, "display_name": "Alice"})

    with app.app_context():
        assert db.session.get(UserProfile, uuid.UUID(user_id)).display_name == "Alice"


def test_user_upserted_updates_existing_profile(app):
    user_id = ids()
    handle(app, "user.upserted", {"user_id": user_id, "display_name": "Alice"})

    handle(app, "user.upserted", {"user_id": user_id, "display_name": "Alice B"})

    with app.app_context():
        assert db.session.get(UserProfile, uuid.UUID(user_id)).display_name == "Alice B"
    assert count(app, UserProfile) == 1


def test_friendship_created_stores_each_pair_once(app):
    a, b = ids(), ids()

    handle(app, "friendship.created", {"user_a": a, "user_b": b})
    handle(app, "friendship.created", {"user_a": b, "user_b": a})  # redelivered / reversed: still one row

    assert count(app, FriendshipCopy) == 1
    with app.app_context():
        assert are_friends(uuid.UUID(b), uuid.UUID(a))


def test_friendship_removed_deletes_pair(app):
    a, b = ids(), ids()
    handle(app, "friendship.created", {"user_a": a, "user_b": b})

    handle(app, "friendship.removed", {"user_a": a, "user_b": b})

    assert count(app, FriendshipCopy) == 0


def test_friendship_removed_for_unknown_pair_is_ignored(app):
    handle(app, "friendship.removed", {"user_a": ids(), "user_b": ids()})

    assert count(app, FriendshipCopy) == 0


@pytest.fixture
def alice_and_bob(client, make_token, auth_header, seed_profile, seed_friends):
    """alice and bob are friends, both logged one workout, alice created a challenge with bob."""
    alice, bob = ids(), ids()
    seed_profile(alice, "Alice")
    seed_profile(bob, "Bob")
    seed_friends(alice, bob)
    tokens = {alice: make_token(sub=alice), bob: make_token(sub=bob)}
    for user_id, token in tokens.items():
        response = client.post("/api/workouts", json={"type": "run", "duration_min": 20}, headers=auth_header(token))
        assert response.status_code == 201
    monday = week_start(datetime.now(timezone.utc).date()).isoformat()
    response = client.post(
        "/api/challenges",
        json={"name": "duel", "week_start": monday, "participant_ids": [bob]},
        headers=auth_header(tokens[alice]),
    )
    assert response.status_code == 201
    return uuid.UUID(alice), uuid.UUID(bob)


def test_user_deleted_removes_all_data_of_that_user(app, alice_and_bob):
    alice, bob = alice_and_bob

    handle(app, "user.deleted", {"user_id": str(bob)})

    assert count(app, Workout, Workout.user_id == bob) == 0
    assert count(app, ChallengeParticipant, ChallengeParticipant.user_id == bob) == 0
    assert count(app, UserProfile, UserProfile.user_id == bob) == 0
    assert count(app, FriendshipCopy) == 0
    # alice's data and her challenge stay
    assert count(app, Workout, Workout.user_id == alice) == 1
    assert count(app, Challenge) == 1


def test_user_deleted_deletes_challenges_created_by_that_user(app, alice_and_bob):
    alice, bob = alice_and_bob

    handle(app, "user.deleted", {"user_id": str(alice)})

    assert count(app, Challenge) == 0
    assert count(app, ChallengeParticipant) == 0
    assert count(app, Workout, Workout.user_id == bob) == 1  # bob keeps his own workouts


def test_unknown_routing_key_raises_value_error(app):
    with pytest.raises(ValueError):
        handle(app, "user.renamed", {"user_id": ids()})


def test_process_message_applies_valid_event(app):
    user_id = ids()
    body = json.dumps({"user_id": user_id, "display_name": "Alice"}).encode()

    assert worker.process_message(app, "user.upserted", body) is True
    assert count(app, UserProfile) == 1


def test_process_message_drops_invalid_json(app):
    assert worker.process_message(app, "user.upserted", b"{not json") is True
    assert count(app, UserProfile) == 0


def test_process_message_drops_event_with_missing_field(app):
    body = json.dumps({"display_name": "no id"}).encode()

    assert worker.process_message(app, "user.upserted", body) is True
    assert count(app, UserProfile) == 0


def test_process_message_drops_event_with_invalid_uuid(app):
    body = json.dumps({"user_id": "not-a-uuid"}).encode()

    assert worker.process_message(app, "user.deleted", body) is True


def test_process_message_requeues_on_unexpected_error(app, monkeypatch):
    def broken(routing_key, payload):
        raise RuntimeError("database down")

    monkeypatch.setattr(worker, "handle_event", broken)
    body = json.dumps({"user_id": ids(), "display_name": "x"}).encode()

    assert worker.process_message(app, "user.upserted", body) is False
