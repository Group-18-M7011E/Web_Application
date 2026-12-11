import uuid
from datetime import date, datetime, timezone

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --- Local copies of user-service data, filled only by events (see app/events.py) ---


class UserProfile(db.Model):
    """Display name of a user, so leaderboards can show names without calling the user-service."""

    __tablename__ = "user_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100))


class FriendshipCopy(db.Model):
    """An accepted friendship. Stored once per pair, with the smaller id in user_a."""

    __tablename__ = "friendships"

    user_a: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_b: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)


def ordered_pair(a: uuid.UUID, b: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    return (a, b) if a < b else (b, a)


def are_friends(a: uuid.UUID, b: uuid.UUID) -> bool:
    return db.session.get(FriendshipCopy, ordered_pair(a, b)) is not None


# --- Data owned by the challenge-service ---


class Workout(db.Model):
    __tablename__ = "workouts"
    __table_args__ = (CheckConstraint("duration_min > 0", name="ck_workout_duration_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    # Always stored in UTC, so week boundaries are the same for everyone.
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    type: Mapped[str] = mapped_column(String(50))
    duration_min: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(500))

    exercises: Mapped[list["WorkoutExercise"]] = relationship(
        cascade="all, delete-orphan", order_by="WorkoutExercise.id"
    )


class WorkoutExercise(db.Model):
    """One strength exercise of a workout: weight x sets x reps (see app/exercises.py)."""

    __tablename__ = "workout_exercises"

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(ForeignKey("workouts.id", ondelete="CASCADE"), index=True)
    exercise: Mapped[str] = mapped_column(String(20))
    weight_kg: Mapped[float] = mapped_column(Float)
    sets: Mapped[int] = mapped_column(Integer)
    reps: Mapped[int] = mapped_column(Integer)


class Challenge(db.Model):
    """A weekly challenge between friends: whoever logs the most workouts in that week wins."""

    __tablename__ = "challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    creator_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    week_start: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    participants: Mapped[list["ChallengeParticipant"]] = relationship(
        back_populates="challenge", cascade="all, delete-orphan"
    )
    invitations: Mapped[list["ChallengeInvitation"]] = relationship(
        back_populates="challenge", cascade="all, delete-orphan"
    )


class ChallengeParticipant(db.Model):
    __tablename__ = "challenge_participants"

    challenge_id: Mapped[int] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    challenge: Mapped[Challenge] = relationship(back_populates="participants")


class ChallengeInvitation(db.Model):
    """A friend invited to a challenge who has not accepted yet. Accepting turns it into a participant."""

    __tablename__ = "challenge_invitations"

    challenge_id: Mapped[int] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, index=True)
    invited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    challenge: Mapped[Challenge] = relationship(back_populates="invitations")
