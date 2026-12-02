from datetime import datetime, timedelta, timezone

from marshmallow import Schema, ValidationError, fields, validate, validates

# Small tolerance for clocks that are a bit ahead of the server's clock.
FUTURE_TOLERANCE = timedelta(minutes=1)


class WorkoutCreateSchema(Schema):
    type = fields.String(required=True, validate=validate.Length(min=1, max=50))
    duration_min = fields.Integer(required=True, validate=validate.Range(min=1, max=600))
    note = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=500))
    # Without a time zone in the input, UTC is assumed. Missing → now.
    performed_at = fields.AwareDateTime(load_default=None, default_timezone=timezone.utc)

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


class WeekQuerySchema(Schema):
    # Any day of the wanted week; the whole Monday–Sunday week (UTC) is returned.
    week = fields.Date(load_default=None)
