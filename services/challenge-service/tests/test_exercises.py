import uuid

import pytest

from app.events import handle_event
from app.extensions import db
from app.models import WorkoutExercise


@pytest.fixture
def alice(make_token):
    return make_token(sub=str(uuid.uuid4()), username="alice")


@pytest.fixture
def log(client, auth_header):
    def _log(token, exercises):
        body = {"type": "strength", "duration_min": 60, "exercises": exercises}
        return client.post("/api/workouts", json=body, headers=auth_header(token))

    return _log


def bench(**overrides):
    return {"exercise": "bench_press", "weight_kg": 80, "sets": 3, "reps": 8, **overrides}


def count_exercises(app):
    with app.app_context():
        return db.session.scalar(db.select(db.func.count()).select_from(WorkoutExercise))


def test_log_workout_with_exercises_returns_them(log, alice):
    response = log(alice, [bench(), {"exercise": "pull_up", "weight_kg": 0, "sets": 4, "reps": 6}])

    assert response.status_code == 201
    exercises = response.get_json()["exercises"]
    assert [(e["exercise"], e["weight_kg"], e["sets"], e["reps"]) for e in exercises] == [
        ("bench_press", 80, 3, 8),
        ("pull_up", 0, 4, 6),
    ]


def test_list_returns_exercises(client, log, alice, auth_header):
    log(alice, [bench(weight_kg=82.5)])

    workouts = client.get("/api/workouts", headers=auth_header(alice)).get_json()

    assert workouts[0]["exercises"][0]["weight_kg"] == 82.5


def test_workout_without_exercises_has_empty_list(client, alice, auth_header):
    response = client.post("/api/workouts", json={"type": "running", "duration_min": 30}, headers=auth_header(alice))

    assert response.status_code == 201
    assert response.get_json()["exercises"] == []


@pytest.mark.parametrize(
    "entry",
    [
        bench(exercise="leg_press"),
        bench(weight_kg=500.5),
        bench(weight_kg=-1),
        bench(sets=0),
        bench(sets=21),
        bench(reps=0),
        bench(reps=101),
    ],
    ids=["unknown-exercise", "over-500-kg", "negative-kg", "zero-sets", "21-sets", "zero-reps", "101-reps"],
)
def test_invalid_exercise_entry_returns_422(log, alice, entry):
    assert log(alice, [entry]).status_code == 422


def test_more_than_10_exercises_returns_422(log, alice):
    assert log(alice, [bench()] * 11).status_code == 422


def test_deleting_workout_deletes_its_exercises(app, client, log, alice, auth_header):
    workout_id = log(alice, [bench(), bench()]).get_json()["id"]

    client.delete(f"/api/workouts/{workout_id}", headers=auth_header(alice))

    assert count_exercises(app) == 0


def test_user_deleted_event_removes_exercises(app, make_token, log):
    user_id = str(uuid.uuid4())
    log(make_token(sub=user_id), [bench()])

    with app.app_context():
        handle_event("user.deleted", {"user_id": user_id})

    assert count_exercises(app) == 0


@pytest.mark.parametrize("workout_type", ["running", "cycling", "other"])
def test_exercises_on_non_strength_workout_return_422(client, alice, auth_header, workout_type):
    body = {"type": workout_type, "duration_min": 30, "exercises": [bench()]}

    response = client.post("/api/workouts", json=body, headers=auth_header(alice))

    assert response.status_code == 422
    assert "exercises" in str(response.get_json())


def test_non_strength_workout_without_exercises_still_works(client, alice, auth_header):
    response = client.post("/api/workouts", json={"type": "running", "duration_min": 30}, headers=auth_header(alice))

    assert response.status_code == 201
