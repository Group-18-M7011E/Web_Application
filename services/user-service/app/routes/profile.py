from flask import g
from flask_smorest import Blueprint, abort
from sqlalchemy import or_

from .. import events
from ..accounts import delete_account
from ..auth import require_auth
from ..extensions import db
from ..models import Friendship, User
from ..schemas import ExportSchema, UserSchema

blp = Blueprint("profile", __name__, url_prefix="/api/users", description="Own profile and account")
BEARER = [{"bearerAuth": []}]


def _own_profile_or_404() -> User:
    user = db.session.get(User, g.user.id)
    if user is None:
        abort(404, message="Profile not found. Call PUT /api/users/me after the first login.")
    return user


@blp.route("/me", methods=["PUT"])
@blp.doc(security=BEARER, description="Creates (201) or updates (200) the own profile from the login token.")
@blp.response(200, UserSchema)
@require_auth()
def put_me():
    user = db.session.get(User, g.user.id)
    created = user is None
    if created:
        user = User(id=g.user.id)
        db.session.add(user)
    # Username and display name come from the verified token, not from the request body.
    user.username = g.user.username
    user.display_name = g.user.display_name
    db.session.commit()

    events.publish("user.upserted", {"user_id": str(user.id), "display_name": user.display_name})
    return user, 201 if created else 200


@blp.route("/me", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, UserSchema)
@require_auth()
def get_me():
    return _own_profile_or_404()


@blp.route("/me/export", methods=["GET"])
@blp.doc(security=BEARER, description="All data the user-service stores about you (GDPR right of access).")
@blp.response(200, ExportSchema)
@require_auth()
def export_me():
    user = _own_profile_or_404()
    friendships = db.session.scalars(
        db.select(Friendship).where(or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id))
    ).all()
    return {"profile": user, "friendships": friendships}


@blp.route("/me", methods=["DELETE"])
@blp.doc(security=BEARER, description="Deletes the account everywhere (GDPR right to erasure).")
@blp.response(204)
@require_auth()
def delete_me():
    delete_account(g.user.id)
