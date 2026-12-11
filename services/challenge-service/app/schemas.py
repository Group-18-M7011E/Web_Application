from datetime import datetime, timedelta, timezone

from marshmallow import Schema, ValidationError, fields, validate, validates, validates_schema

from .exercises import EXERCISES

# Small tolerance for clocks that are a bit ahead of the server's clock.
FUTURE_TOLERANCE = timedelta(minutes=1)


class ExerciseEntrySchema(Schema):
    exercise = fields.String(required=True, validate=validate.OneOf(list(EXERCISES)))
    weight_kg = fields.Float(required=True, validate=validate.Range(min=0, max=500))
    sets = fields.Integer(required=True, validate=validate.Range(min=1, max=20))
    reps = fields.Integer(required=True, validate=validate.Range(min=1, max=100))


class WorkoutCreateSchema(Schema):
    type = fields.String(required=True, validate=validate.Length(min=1, max=50))
    duration_min = fields.Integer(required=True, validate=validate.Range(min=1, max=600))
    note = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=500))
    # Without a time zone in the input, UTC is assumed. Missing → now.
    performed_at = fields.AwareDateTime(load_default=None, default_timezone=timezone.utc)
    exercises = fields.List(fields.Nested(ExerciseEntrySchema), load_default=list, validate=validate.Length(max=10))

    @validates_schema
    def exercises_only_for_strength(self, data, **kwargs):
        if data.get("exercises") and data.get("type") != "strength":
            raise ValidationError("Exercises can only be logged for strength workouts.", field_name="exercises")

    @validates("performed_at")
    def not_in_future(self, value, **kwargs):
        if value is not None and value > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
            raise ValidationError("performed_at must not be in the future")


class WorkoutSchema(Schema):
    id = fields.Integer(dump_only=True)
    user_id = fields.UUID(dump_only=True)
    performed_at = fields.DateTime(dump_only=True)
    type = fields.String(dump_only=True)
    duration_min = fields.Integer(dump_only=True)
    note = fields.String(dump_only=True, allow_none=True)
    exercises = fields.List(fields.Nested(ExerciseEntrySchema), dump_only=True)


class WeekQuerySchema(Schema):
    # Any day of the wanted week; the whole Monday–Sunday week (UTC) is returned.
    week = fields.Date(load_default=None)


class ChallengeCreateSchema(Schema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=100))
    # Must be a Monday of the current or a later week (checked in the route, it needs "today").
    week_start = fields.Date(required=True)
    participant_ids = fields.List(fields.UUID(), load_default=list, validate=validate.Length(max=20))


class ParticipantSchema(Schema):
    user_id = fields.UUID(dump_only=True)
    display_name = fields.String(dump_only=True)


class ChallengeSchema(Schema):
    id = fields.Integer(dump_only=True)
    name = fields.String(dump_only=True)
    creator_id = fields.UUID(dump_only=True)
    week_start = fields.Date(dump_only=True)
    created_at = fields.DateTime(dump_only=True)
    participants = fields.List(fields.Nested(ParticipantSchema), dump_only=True)
    invited = fields.List(fields.Nested(ParticipantSchema), dump_only=True)  # not accepted yet


class InvitationSchema(Schema):
    challenge_id = fields.Integer(dump_only=True)
    name = fields.String(dump_only=True)
    week_start = fields.Date(dump_only=True)
    creator_id = fields.UUID(dump_only=True)
    creator_name = fields.String(dump_only=True)
    invited_at = fields.DateTime(dump_only=True)


class LeaderboardRowSchema(Schema):
    rank = fields.Integer(dump_only=True)
    user_id = fields.UUID(dump_only=True)
    display_name = fields.String(dump_only=True)
    workouts = fields.Integer(dump_only=True)


class PersonalGoalSchema(Schema):
    exercise = fields.String(dump_only=True)
    label = fields.String(dump_only=True)
    unit = fields.String(dump_only=True)
    last_week_best = fields.Float(dump_only=True, allow_none=True)
    target = fields.Integer(dump_only=True)
    this_week_best = fields.Float(dump_only=True)
    done = fields.Boolean(dump_only=True)


class PersonalChallengeSchema(Schema):
    week_start = fields.Date(dump_only=True)
    goals = fields.List(fields.Nested(PersonalGoalSchema), dump_only=True)
    reached = fields.Integer(dump_only=True)
    total = fields.Integer(dump_only=True)
