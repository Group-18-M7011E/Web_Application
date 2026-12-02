import uuid

from flask import g
from flask_smorest import Blueprint, abort
from sqlalchemy import and_, or_

from .. import events
from ..accounts import own_profile_or_404
from ..auth import require_auth
from ..extensions import db
from ..models import Friendship, FriendshipStatus, User
from ..schemas import (
    FriendRequestCreateSchema,
    FriendRequestListSchema,
    FriendRequestSchema,
    SearchQuerySchema,
    UserSchema,
)

blp = Blueprint("friends", __name__, url_prefix="/api/users", description="Friends and user search")
BEARER = [{"bearerAuth": []}]
SEARCH_LIMIT = 20


def _between(a: uuid.UUID, b: uuid.UUID):
    """SQL condition: a friendship row between a and b, in either direction."""
    return or_(
        and_(Friendship.requester_id == a, Friendship.addressee_id == b),
        and_(Friendship.requester_id == b, Friendship.addressee_id == a),
    )


def _pair_event(a: uuid.UUID, b: uuid.UUID) -> dict:
    # Always the smaller id first, so the challenge-service stores each pair exactly once.
    user_a, user_b = sorted([str(a), str(b)])
    return {"user_a": user_a, "user_b": user_b}


def _escape_like(text: str) -> str:
    # % and _ are wildcards in SQL LIKE; escape them so a search for "a_b" finds only "a_b".
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@blp.route("/search", methods=["GET"])
@blp.doc(security=BEARER, description="Find other users by part of their username (case-insensitive).")
@blp.arguments(SearchQuerySchema, location="query")
@blp.response(200, UserSchema(many=True))
@require_auth()
def search(query):
    pattern = f"%{_escape_like(query['q'])}%"
    return db.session.scalars(
        db.select(User)
        .where(User.username.ilike(pattern, escape="\\"), User.id != g.user.id)
        .order_by(User.username)
        .limit(SEARCH_LIMIT)
    ).all()


@blp.route("/me/friend-requests", methods=["POST"])
@blp.doc(security=BEARER)
@blp.arguments(FriendRequestCreateSchema)
@blp.response(201, FriendRequestSchema)
@require_auth()
def send_request(data):
    me = own_profile_or_404()
    other = db.session.scalar(db.select(User).where(User.username == data["username"]))
    if other is None:
        abort(404, message="User not found")
    if other.id == me.id:
        abort(422, message="You cannot send a friend request to yourself")
    if db.session.scalar(db.select(Friendship).where(_between(me.id, other.id))) is not None:
        abort(409, message="A friend request or friendship with this user already exists")

    friend_request = Friendship(requester=me, addressee=other)
    db.session.add(friend_request)
    db.session.commit()
    return friend_request


@blp.route("/me/friend-requests", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, FriendRequestListSchema)
@require_auth()
def list_requests():
    pending = db.select(Friendship).where(Friendship.status == FriendshipStatus.pending)
    return {
        "incoming": db.session.scalars(pending.where(Friendship.addressee_id == g.user.id)).all(),
        "outgoing": db.session.scalars(pending.where(Friendship.requester_id == g.user.id)).all(),
    }


@blp.route("/me/friend-requests/<int:request_id>/accept", methods=["POST"])
@blp.doc(security=BEARER)
@blp.response(200, FriendRequestSchema)
@require_auth()
def accept_request(request_id: int):
    friend_request = db.session.get(Friendship, request_id)
    if friend_request is None:
        abort(404, message="Friend request not found")
    if friend_request.addressee_id != g.user.id:
        abort(403, message="Only the addressee can accept a friend request")
    if friend_request.status == FriendshipStatus.accepted:
        abort(409, message="Friend request already accepted")

    friend_request.status = FriendshipStatus.accepted
    db.session.commit()
    events.publish("friendship.created", _pair_event(friend_request.requester_id, friend_request.addressee_id))
    return friend_request


@blp.route("/me/friend-requests/<int:request_id>", methods=["DELETE"])
@blp.doc(security=BEARER, description="Decline (addressee) or withdraw (requester) a pending request.")
@blp.response(204)
@require_auth()
def delete_request(request_id: int):
    friend_request = db.session.get(Friendship, request_id)
    if friend_request is None:
        abort(404, message="Friend request not found")
    if g.user.id not in (friend_request.requester_id, friend_request.addressee_id):
        abort(403, message="Not your friend request")
    if friend_request.status == FriendshipStatus.accepted:
        abort(409, message="Already friends; use DELETE /api/users/me/friends/{user_id}")
    db.session.delete(friend_request)
    db.session.commit()


@blp.route("/me/friends", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, UserSchema(many=True))
@require_auth()
def list_friends():
    me = g.user.id
    friendships = db.session.scalars(
        db.select(Friendship).where(
            Friendship.status == FriendshipStatus.accepted,
            or_(Friendship.requester_id == me, Friendship.addressee_id == me),
        )
    ).all()
    friends = [f.addressee if f.requester_id == me else f.requester for f in friendships]
    return sorted(friends, key=lambda user: user.username)


@blp.route("/me/friends/<uuid:friend_id>", methods=["DELETE"])
@blp.doc(security=BEARER)
@blp.response(204)
@require_auth()
def remove_friend(friend_id: uuid.UUID):
    friendship = db.session.scalar(
        db.select(Friendship).where(_between(g.user.id, friend_id), Friendship.status == FriendshipStatus.accepted)
    )
    if friendship is None:
        abort(404, message="Not friends with this user")
    db.session.delete(friendship)
    db.session.commit()
    events.publish("friendship.removed", _pair_event(g.user.id, friend_id))
