"""Strength exercises and the personal weekly challenge.

Goal per exercise = 80 % of the best single-session volume of the previous week (rounded up);
without data from last week a fixed entry target applies. A goal is reached when one session this
week reaches it. The challenge is computed on every request, so nothing extra is stored.
"""
import math
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from .extensions import db
from .models import Workout, WorkoutExercise
from .weeks import week_bounds

TARGET_SHARE = 0.8


@dataclass(frozen=True)
class Exercise:
    label: str
    unit: str  # "kg": volume = weight x sets x reps; "reps": volume = sets x reps
    entry_target: int  # goal when there is no session of this exercise last week


# The order here is the order in the API response and the frontend.
EXERCISES: dict[str, Exercise] = {
    "squat": Exercise("Squat", "kg", 960),
    "bench_press": Exercise("Bench press", "kg", 720),
    "deadlift": Exercise("Deadlift", "kg", 960),
    "overhead_press": Exercise("Overhead press", "kg", 480),
    "barbell_row": Exercise("Barbell row", "kg", 720),
    # Pull-ups count reps: body-weight pull-ups are logged with 0 kg, so kg-volume would always be 0.
    "pull_up": Exercise("Pull-up", "reps", 15),
}


def session_volume(exercise: str, weight_kg: float, sets: int, reps: int) -> float:
    if EXERCISES[exercise].unit == "reps":
        return sets * reps
    return weight_kg * sets * reps


def target_for(last_week_best: float) -> int:
    # round() first: 0.8 * 1980 is 1584.0000000000002 in floating point and must not become 1585.
    return math.ceil(round(TARGET_SHARE * last_week_best, 6))


def _best_sessions(user_id: uuid.UUID, start, end) -> dict[str, float]:
    """Best single-session volume per exercise of one user in [start, end)."""
    entries = db.session.scalars(
        db.select(WorkoutExercise)
        .join(Workout)
        .where(Workout.user_id == user_id, Workout.performed_at >= start, Workout.performed_at < end)
    )
    best: dict[str, float] = {}
    for entry in entries:
        volume = session_volume(entry.exercise, entry.weight_kg, entry.sets, entry.reps)
        best[entry.exercise] = max(best.get(entry.exercise, 0), volume)
    return best


def personal_challenge(user_id: uuid.UUID, today: date) -> dict:
    this_start, this_end = week_bounds(today)
    last_start, last_end = week_bounds(today - timedelta(days=7))
    last_week = _best_sessions(user_id, last_start, last_end)
    this_week = _best_sessions(user_id, this_start, this_end)

    goals = []
    for key, exercise in EXERCISES.items():
        last_best = last_week.get(key)
        target = target_for(last_best) if last_best else exercise.entry_target
        achieved = this_week.get(key, 0)
        goals.append(
            {
                "exercise": key,
                "label": exercise.label,
                "unit": exercise.unit,
                "last_week_best": last_best,
                "target": target,
                "this_week_best": achieved,
                "done": achieved >= target,
            }
        )
    return {
        "week_start": this_start.date(),
        "goals": goals,
        "reached": sum(goal["done"] for goal in goals),
        "total": len(goals),
    }
