import uuid
from datetime import datetime, time, timedelta, timezone

import pytest

from app.weeks import week_start

ORDER = ["squat", "bench_press", "deadlift", "overhead_press", "barbell_row", "pull_up"]
ENTRY_TARGETS = {"squat": 960, "bench_press": 720, "deadlift": 960, "overhead_press": 480, "barbell_row": 720, "pull_up": 15}


def this_monday():
    return week_start(datetime.now(timezone.utc).date())


def last_week():
    """Tuesday 12:00 UTC of the previous week."""
    return datetime.combine(this_monday() - timedelta(days=6), time(12), timezone.utc)


def two_weeks_ago():
    return datetime.combine(this_monday() - timedelta(days=13), time(12), timezone.utc)


@pytest.fixture
def alice(make_token):
    return make_token(sub=str(uuid.uuid4()), username="alice")


@pytest.fixture
def log(client, auth_header):
    def _log(token, exercise, weight_kg, sets, reps, when=None):
        body = {
            "type": "strength",
            "duration_min": 60,
            "exercises": [{"exercise": exercise, "weight_kg": weight_kg, "sets": sets, "reps": reps}],
        }
        if when is not None:
            body["performed_at"] = when.isoformat()
        assert client.post("/api/workouts", json=body, headers=auth_header(token)).status_code == 201

    return _log


@pytest.fixture
def personal(client, auth_header):
    def _personal(token):
        response = client.get("/api/challenges/personal", headers=auth_header(token))
        assert response.status_code == 200
        body = response.get_json()
        return body, {goal["exercise"]: goal for goal in body["goals"]}

    return _personal


def test_without_data_every_exercise_has_its_entry_target(personal, alice):
    body, goals = personal(alice)

    assert [g["exercise"] for g in body["goals"]] == ORDER
    assert {name: g["target"] for name, g in goals.items()} == ENTRY_TARGETS
    assert all(g["last_week_best"] is None and g["this_week_best"] == 0 and not g["done"] for g in goals.values())
    assert body["week_start"] == this_monday().isoformat()
    assert (body["reached"], body["total"]) == (0, 6)


def test_target_is_80_percent_of_best_session_last_week(log, personal, alice):
    log(alice, "bench_press", 80, 3, 8, when=last_week())  # 1920 kg
    log(alice, "bench_press", 85, 3, 5, when=last_week())  # 1275 kg

    _, goals = personal(alice)

    assert goals["bench_press"]["last_week_best"] == 1920
    assert goals["bench_press"]["target"] == 1536
    assert goals["bench_press"]["unit"] == "kg"


def test_target_has_no_float_rounding_error(log, personal, alice):
    log(alice, "squat", 82.5, 3, 8, when=last_week())  # 1980 kg; 0.8 * 1980 = 1584.0000000000002 in floating point

    _, goals = personal(alice)

    assert goals["squat"]["target"] == 1584


def test_pull_ups_count_reps(log, personal, alice):
    log(alice, "pull_up", 0, 4, 6, when=last_week())  # 24 reps

    _, goals = personal(alice)

    assert goals["pull_up"]["unit"] == "reps"
    assert goals["pull_up"]["last_week_best"] == 24
    assert goals["pull_up"]["target"] == 20  # ceil(0.8 * 24 = 19.2)


def test_goal_is_done_when_one_session_this_week_reaches_target(log, personal, alice):
    log(alice, "deadlift", 100, 3, 5, when=last_week())  # 1500 kg -> target 1200
    log(alice, "deadlift", 100, 3, 4)  # 1200 kg this week

    body, goals = personal(alice)

    assert goals["deadlift"]["this_week_best"] == 1200
    assert goals["deadlift"]["done"] is True
    assert body["reached"] == 1


def test_sessions_below_target_do_not_add_up(log, personal, alice):
    log(alice, "deadlift", 100, 3, 5, when=last_week())  # target 1200
    log(alice, "deadlift", 100, 2, 5)  # 1000 kg
    log(alice, "deadlift", 100, 2, 5)  # 1000 kg again

    _, goals = personal(alice)

    assert goals["deadlift"]["this_week_best"] == 1000
    assert goals["deadlift"]["done"] is False


def test_other_users_workouts_are_ignored(log, personal, alice, make_token):
    log(make_token(username="bob"), "bench_press", 100, 5, 5, when=last_week())

    _, goals = personal(alice)

    assert goals["bench_press"]["target"] == ENTRY_TARGETS["bench_press"]


def test_workouts_older_than_last_week_are_ignored(log, personal, alice):
    log(alice, "bench_press", 100, 5, 5, when=two_weeks_ago())

    _, goals = personal(alice)

    assert goals["bench_press"]["last_week_best"] is None
    assert goals["bench_press"]["target"] == ENTRY_TARGETS["bench_press"]


def test_personal_challenge_requires_token(client):
    assert client.get("/api/challenges/personal").status_code == 401
