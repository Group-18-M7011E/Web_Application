import uuid
from datetime import datetime, timedelta, timezone

import pytest


@pytest.fixture
def alice(make_token):
    return make_token(sub=str(uuid.uuid4()), username="alice")


@pytest.fixture
def log(client, auth_header):
    def _log(token, **fields):
        body = {"type": "strength", "duration_min": 45, **fields}
        return client.post("/api/workouts", json=body, headers=auth_header(token))

    return _log


def iso(dt: datetime) -> str:
    return dt.isoformat()


def test_log_workout_returns_201(log, alice):
    response = log(alice, type="running", duration_min=30, note="5k", performed_at="2026-11-24T18:00:00Z")

    assert response.status_code == 201
    body = response.get_json()
    assert body["type"] == "running"
    assert body["duration_min"] == 30
    assert body["note"] == "5k"
    assert body["performed_at"].startswith("2026-11-24T18:00:00")


def test_performed_at_defaults_to_now(log, alice):
    before = datetime.now(timezone.utc).replace(tzinfo=None)

    body = log(alice).get_json()

    logged = datetime.fromisoformat(body["performed_at"]).replace(tzinfo=None)
    assert abs((logged - before).total_seconds()) < 60


def test_list_returns_only_own_workouts(client, log, alice, make_token, auth_header):
    bob = make_token(username="bob")
    log(alice, type="mine")
    log(bob, type="his")

    response = client.get("/api/workouts", headers=auth_header(alice))

    assert response.status_code == 200
    assert [w["type"] for w in response.get_json()] == ["mine"]


def test_list_filters_by_week(client, log, alice, auth_header):
    log(alice, type="this-week", performed_at="2026-11-24T10:00:00Z")
    log(alice, type="week-before", performed_at="2026-11-17T10:00:00Z")

    response = client.get("/api/workouts?week=2026-11-25", headers=auth_header(alice))

    assert [w["type"] for w in response.get_json()] == ["this-week"]


def test_time_zone_offset_is_converted_to_utc_for_weeks(client, log, alice, auth_header):
    # Monday 00:30 in Sweden (UTC+1) is still Sunday 23:30 UTC, i.e. the previous week.
    log(alice, performed_at="2026-11-30T00:30:00+01:00")

    previous_week = client.get("/api/workouts?week=2026-11-29", headers=auth_header(alice)).get_json()
    this_week = client.get("/api/workouts?week=2026-11-30", headers=auth_header(alice)).get_json()

    assert len(previous_week) == 1
    assert this_week == []


def test_zero_duration_returns_422(log, alice):
    assert log(alice, duration_min=0).status_code == 422


def test_negative_duration_returns_422(log, alice):
    assert log(alice, duration_min=-5).status_code == 422


def test_missing_type_returns_422(client, alice, auth_header):
    response = client.post("/api/workouts", json={"duration_min": 30}, headers=auth_header(alice))

    assert response.status_code == 422


def test_too_long_note_returns_422(log, alice):
    assert log(alice, note="x" * 501).status_code == 422


def test_future_workout_returns_422(log, alice):
    tomorrow = datetime.now(timezone.utc) + timedelta(days=1)

    assert log(alice, performed_at=iso(tomorrow)).status_code == 422


def test_delete_own_workout_returns_204(client, log, alice, auth_header):
    workout_id = log(alice).get_json()["id"]

    response = client.delete(f"/api/workouts/{workout_id}", headers=auth_header(alice))

    assert response.status_code == 204
    assert client.get("/api/workouts", headers=auth_header(alice)).get_json() == []


def test_delete_others_workout_returns_404(client, log, alice, make_token, auth_header):
    workout_id = log(alice).get_json()["id"]
    bob = make_token(username="bob")

    # 404, not 403: other users must not even learn that the id exists.
    assert client.delete(f"/api/workouts/{workout_id}", headers=auth_header(bob)).status_code == 404


def test_delete_unknown_workout_returns_404(client, alice, auth_header):
    assert client.delete("/api/workouts/999", headers=auth_header(alice)).status_code == 404


def test_workouts_without_token_return_401(client):
    assert client.get("/api/workouts").status_code == 401
    assert client.post("/api/workouts", json={"type": "x", "duration_min": 1}).status_code == 401
