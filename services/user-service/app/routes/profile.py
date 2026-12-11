from flask import g
from flask_smorest import Blueprint, abort
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from .. import events
from ..accounts import delete_account, own_profile_or_404
from ..auth import require_auth
from ..extensions import db
from ..models import Friendship, PrivacyConsent, User
from ..schemas import ExportSchema, UserSchema

blp = Blueprint("profile", __name__, url_prefix="/api/users", description="Own profile and account")
BEARER = [{"bearerAuth": []}]


def _find_user(user_id) -> User | None:
    return db.session.get(User, user_id)


def _copy_from_token(user: User) -> None:
    # Username and display name come from the verified token, not from the request body.
    user.username = g.user.username
    user.display_name = g.user.display_name


@blp.route("/me", methods=["PUT"])
@blp.doc(security=BEARER, description="Creates (201) or updates (200) the own profile from the login token.")
@blp.response(200, UserSchema)
@require_auth()
def put_me():
    user = _find_user(g.user.id)
    created = user is None
    if created:
        user = User(id=g.user.id)
        db.session.add(user)
    _copy_from_token(user)
    try:
        db.session.commit()
    except IntegrityError:
        # Another request created this profile at the same moment (e.g. two tabs, or React calling
        # the effect twice in development). Update that profile instead of failing with 500.
        db.session.rollback()
        user = _find_user(g.user.id)
        if user is None:
            # The insert failed for another reason: the username belongs to a different account.
            abort(409, message="Username is already used by another account")
        _copy_from_token(user)
        db.session.commit()
        created = False

    events.publish("user.upserted", {"user_id": str(user.id), "display_name": user.display_name})
    return user, 201 if created else 200


@blp.route("/me", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, UserSchema)
@require_auth()
def get_me():
    return own_profile_or_404()


@blp.route("/me/export", methods=["GET"])
@blp.doc(security=BEARER, description="All data the user-service stores about you (GDPR right of access).")
@blp.response(200, ExportSchema)
@require_auth()
def export_me():
    user = own_profile_or_404()
    friendships = db.session.scalars(
        db.select(Friendship).where(or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id))
    ).all()
    return {"profile": user, "friendships": friendships, "consent": db.session.get(PrivacyConsent, user.id)}


@blp.route("/me", methods=["DELETE"])
@blp.doc(security=BEARER, description="Deletes the account everywhere (GDPR right to erasure).")
@blp.response(204)
@require_auth()
def delete_me():
    delete_account(g.user.id)
