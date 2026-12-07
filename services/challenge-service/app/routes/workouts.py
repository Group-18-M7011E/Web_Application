from datetime import datetime, timezone

from flask import g
from flask_smorest import Blueprint, abort

from ..auth import require_auth
from ..extensions import db
from ..models import Workout, WorkoutExercise
from ..schemas import WeekQuerySchema, WorkoutCreateSchema, WorkoutSchema
from ..weeks import week_bounds

blp = Blueprint("workouts", __name__, url_prefix="/api/workouts", description="Own workouts")
BEARER = [{"bearerAuth": []}]


@blp.route("", methods=["POST"])
@blp.doc(security=BEARER)
@blp.arguments(WorkoutCreateSchema)
@blp.response(201, WorkoutSchema)
@require_auth()
def log_workout(data):
    performed_at = data["performed_at"] or datetime.now(timezone.utc)
    workout = Workout(
        user_id=g.user.id,
        performed_at=performed_at.astimezone(timezone.utc),
        type=data["type"],
        duration_min=data["duration_min"],
        note=data["note"],
        exercises=[WorkoutExercise(**entry) for entry in data["exercises"]],
    )
    db.session.add(workout)
    db.session.commit()
    return workout


@blp.route("", methods=["GET"])
@blp.doc(security=BEARER, description="Own workouts, newest first; with ?week=<date> only that week.")
@blp.arguments(WeekQuerySchema, location="query")
@blp.response(200, WorkoutSchema(many=True))
@require_auth()
def list_workouts(query):
    statement = db.select(Workout).where(Workout.user_id == g.user.id)
    if query["week"] is not None:
        start, end = week_bounds(query["week"])
        statement = statement.where(Workout.performed_at >= start, Workout.performed_at < end)
    return db.session.scalars(statement.order_by(Workout.performed_at.desc())).all()


@blp.route("/<int:workout_id>", methods=["DELETE"])
@blp.doc(security=BEARER)
@blp.response(204)
@require_auth()
def delete_workout(workout_id: int):
    workout = db.session.get(Workout, workout_id)
    # Someone else's workout is reported as "not found", so ids of other users' data are not revealed.
    if workout is None or workout.user_id != g.user.id:
        abort(404, message="Workout not found")
    db.session.delete(workout)
    db.session.commit()
