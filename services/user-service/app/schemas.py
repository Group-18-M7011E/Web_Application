from marshmallow import Schema, fields, validate

from .models import FriendshipStatus


class UserSchema(Schema):
    id = fields.UUID(dump_only=True)
    username = fields.String(dump_only=True)
    display_name = fields.String(dump_only=True)
    created_at = fields.DateTime(dump_only=True)


class FriendshipExportSchema(Schema):
    id = fields.Integer(dump_only=True)
    requester_id = fields.UUID(dump_only=True)
    addressee_id = fields.UUID(dump_only=True)
    status = fields.Enum(FriendshipStatus, by_value=True, dump_only=True)
    created_at = fields.DateTime(dump_only=True)


class ConsentExportSchema(Schema):
    version = fields.String(dump_only=True)
    accepted_at = fields.DateTime(dump_only=True)


class ExportSchema(Schema):
    """Everything the user-service stores about one user (GDPR right of access)."""

    profile = fields.Nested(UserSchema)
    friendships = fields.List(fields.Nested(FriendshipExportSchema))
    consent = fields.Nested(ConsentExportSchema, allow_none=True)


class ConsentSchema(Schema):
    required_version = fields.String(dump_only=True)
    accepted_version = fields.String(dump_only=True, allow_none=True)
    accepted_at = fields.DateTime(dump_only=True, allow_none=True)
    up_to_date = fields.Boolean(dump_only=True)


class ConsentAcceptSchema(Schema):
    version = fields.String(required=True, validate=validate.Length(min=1, max=20))


class FriendRequestCreateSchema(Schema):
    username = fields.String(required=True, validate=validate.Length(min=1, max=50))


class FriendRequestSchema(Schema):
    id = fields.Integer(dump_only=True)
    requester = fields.Nested(UserSchema, dump_only=True)
    addressee = fields.Nested(UserSchema, dump_only=True)
    status = fields.Enum(FriendshipStatus, by_value=True, dump_only=True)
    created_at = fields.DateTime(dump_only=True)


class FriendRequestListSchema(Schema):
    incoming = fields.List(fields.Nested(FriendRequestSchema))
    outgoing = fields.List(fields.Nested(FriendRequestSchema))


class SearchQuerySchema(Schema):
    q = fields.String(required=True, validate=validate.Length(min=2, max=50))
