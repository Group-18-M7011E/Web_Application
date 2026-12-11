"""Applies events from the user-service to the challenge-service's own database.

Every handler is idempotent (upsert / delete-if-exists): if RabbitMQ delivers a message twice,
the result is the same as delivering it once.
"""
import uuid

from sqlalchemy import and_, or_

from .extensions import db
from .models import (
    Challenge,
    ChallengeInvitation,
    ChallengeParticipant,
    FriendshipCopy,
    UserProfile,
    Workout,
    WorkoutExercise,
    ordered_pair,
)

MAX_NAME_LENGTH = 100


def _uuid(payload: dict, key: str) -> uuid.UUID:
    # KeyError if the field is missing, ValueError if it is not a UUID: both mean "malformed event".
    return uuid.UUID(str(payload[key]))


def _user_upserted(payload: dict) -> None:
    user_id = _uuid(payload, "user_id")
    display_name = str(payload["display_name"])[:MAX_NAME_LENGTH]
    profile = db.session.get(UserProfile, user_id)
    if profile is None:
        db.session.add(UserProfile(user_id=user_id, display_name=display_name))
    else:
        profile.display_name = display_name


def _friendship_created(payload: dict) -> None:
    user_a, user_b = ordered_pair(_uuid(payload, "user_a"), _uuid(payload, "user_b"))
    if db.session.get(FriendshipCopy, (user_a, user_b)) is None:
        db.session.add(FriendshipCopy(user_a=user_a, user_b=user_b))


def _friendship_removed(payload: dict) -> None:
    user_a, user_b = ordered_pair(_uuid(payload, "user_a"), _uuid(payload, "user_b"))
    db.session.execute(
        db.delete(FriendshipCopy).where(FriendshipCopy.user_a == user_a, FriendshipCopy.user_b == user_b)
    )
    # Open invitations between the two expire: challenges may only include friends.
    def created_by(creator):
        return db.select(Challenge.id).where(Challenge.creator_id == creator)

    db.session.execute(
        db.delete(ChallengeInvitation).where(
            or_(
                and_(ChallengeInvitation.user_id == user_b, ChallengeInvitation.challenge_id.in_(created_by(user_a))),
                and_(ChallengeInvitation.user_id == user_a, ChallengeInvitation.challenge_id.in_(created_by(user_b))),
            )
        )
    )


def _user_deleted(payload: dict) -> None:
    """GDPR right to erasure: remove everything this service stores about the user."""
    user_id = _uuid(payload, "user_id")
    # Challenges the user created disappear for everyone (participants are deleted with them).
    for challenge in db.session.scalars(db.select(Challenge).where(Challenge.creator_id == user_id)).all():
        db.session.delete(challenge)
    db.session.flush()
    db.session.execute(db.delete(ChallengeParticipant).where(ChallengeParticipant.user_id == user_id))
    db.session.execute(db.delete(ChallengeInvitation).where(ChallengeInvitation.user_id == user_id))
    # Exercises first: a bulk delete skips ORM cascades, and SQLite (tests) does not enforce ON DELETE CASCADE.
    db.session.execute(
        db.delete(WorkoutExercise).where(
            WorkoutExercise.workout_id.in_(db.select(Workout.id).where(Workout.user_id == user_id))
        )
    )
    db.session.execute(db.delete(Workout).where(Workout.user_id == user_id))
    db.session.execute(
        db.delete(FriendshipCopy).where(or_(FriendshipCopy.user_a == user_id, FriendshipCopy.user_b == user_id))
    )
    db.session.execute(db.delete(UserProfile).where(UserProfile.user_id == user_id))


HANDLERS = {
    "user.upserted": _user_upserted,
    "user.deleted": _user_deleted,
    "friendship.created": _friendship_created,
    "friendship.removed": _friendship_removed,
}


def handle_event(routing_key: str, payload: dict) -> None:
    handler = HANDLERS.get(routing_key)
    if handler is None:
        raise ValueError(f"Unknown event type {routing_key!r}")
    handler(payload)
    db.session.commit()
