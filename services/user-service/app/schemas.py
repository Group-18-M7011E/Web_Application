from marshmallow import Schema, fields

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


class ExportSchema(Schema):
    """Everything the user-service stores about one user (GDPR right of access)."""

    profile = fields.Nested(UserSchema)
    friendships = fields.List(fields.Nested(FriendshipExportSchema))
