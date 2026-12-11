from datetime import datetime, timezone

from flask import g
from flask_smorest import Blueprint, abort
from sqlalchemy import and_, func

from ..auth import require_auth
from ..exercises import personal_challenge
from ..extensions import db
from ..models import Challenge, ChallengeInvitation, ChallengeParticipant, UserProfile, Workout, are_friends
from ..schemas import (
    ChallengeCreateSchema,
    ChallengeSchema,
    InvitationSchema,
    LeaderboardRowSchema,
    PersonalChallengeSchema,
)
from ..weeks import is_monday, week_bounds, week_start

blp = Blueprint("challenges", __name__, url_prefix="/api/challenges", description="Weekly challenges between friends")
BEARER = [{"bearerAuth": []}]
UNKNOWN_NAME = "Unknown user"  # shown until the user.upserted event for this user has arrived


def _display_name():
    return func.coalesce(UserProfile.display_name, UNKNOWN_NAME)


def _to_dict(challenge: Challenge) -> dict:
    participant_ids = [p.user_id for p in challenge.participants]
    invited_ids = [i.user_id for i in challenge.invitations]
    names = dict(
        db.session.execute(
            db.select(UserProfile.user_id, UserProfile.display_name).where(
                UserProfile.user_id.in_(participant_ids + invited_ids)
            )
        ).all()
    )

    def people(user_ids):
        return [{"user_id": uid, "display_name": names.get(uid, UNKNOWN_NAME)} for uid in user_ids]

    return {
        "id": challenge.id,
        "name": challenge.name,
        "creator_id": challenge.creator_id,
        "week_start": challenge.week_start,
        "created_at": challenge.created_at,
        "participants": people(participant_ids),
        "invited": people(invited_ids),
    }


def _visible_challenge_or_abort(challenge_id: int) -> Challenge:
    """The challenge if the user takes part in it (or is admin); 404 if it does not exist, 403 otherwise."""
    challenge = db.session.get(Challenge, challenge_id)
    if challenge is None:
        abort(404, message="Challenge not found")
    is_participant = any(p.user_id == g.user.id for p in challenge.participants)
    if not is_participant and "admin" not in g.user.roles:
        abort(403, message="You do not take part in this challenge")
    return challenge


@blp.route("", methods=["POST"])
@blp.doc(security=BEARER, description="Creates a challenge for one week and invites friends of the creator.")
@blp.arguments(ChallengeCreateSchema)
@blp.response(201, ChallengeSchema)
@require_auth()
def create_challenge(data):
    me = g.user.id
    if not is_monday(data["week_start"]):
        abort(422, message="week_start must be a Monday")
    if data["week_start"] < week_start(datetime.now(timezone.utc).date()):
        abort(422, message="week_start must not be in a past week")

    # Order-preserving de-duplication; the creator is added separately below.
    invited = [uid for uid in dict.fromkeys(data["participant_ids"]) if uid != me]
    not_friends = [str(uid) for uid in invited if not are_friends(me, uid)]
    if not_friends:
        abort(422, message="You can only invite friends", errors={"participant_ids": not_friends})

    # The creator takes part right away; invited friends only after they accept.
    challenge = Challenge(name=data["name"], creator_id=me, week_start=data["week_start"])
    challenge.participants = [ChallengeParticipant(user_id=me)]
    challenge.invitations = [ChallengeInvitation(user_id=uid) for uid in invited]
    db.session.add(challenge)
    db.session.commit()
    return _to_dict(challenge)


@blp.route("", methods=["GET"])
@blp.doc(security=BEARER, description="Challenges you take part in, newest week first.")
@blp.response(200, ChallengeSchema(many=True))
@require_auth()
def list_challenges():
    challenges = db.session.scalars(
        db.select(Challenge)
        .join(ChallengeParticipant)
        .where(ChallengeParticipant.user_id == g.user.id)
        .order_by(Challenge.week_start.desc(), Challenge.id.desc())
    ).all()
    return [_to_dict(c) for c in challenges]


@blp.route("/invitations", methods=["GET"])
@blp.doc(security=BEARER, description="Challenges you are invited to and have not answered yet.")
@blp.response(200, InvitationSchema(many=True))
@require_auth()
def list_invitations():
    rows = db.session.execute(
        db.select(ChallengeInvitation, Challenge, _display_name().label("creator_name"))
        .join(Challenge, Challenge.id == ChallengeInvitation.challenge_id)
        .outerjoin(UserProfile, UserProfile.user_id == Challenge.creator_id)
        .where(ChallengeInvitation.user_id == g.user.id)
        .order_by(ChallengeInvitation.invited_at.desc())
    ).all()
    return [
        {
            "challenge_id": challenge.id,
            "name": challenge.name,
            "week_start": challenge.week_start,
            "creator_id": challenge.creator_id,
            "creator_name": creator_name,
            "invited_at": invitation.invited_at,
        }
        for invitation, challenge, creator_name in rows
    ]


def _own_invitation_or_404(challenge_id: int) -> ChallengeInvitation:
    invitation = db.session.get(ChallengeInvitation, (challenge_id, g.user.id))
    if invitation is None:
        abort(404, message="No open invitation to this challenge")
    return invitation


@blp.route("/<int:challenge_id>/invitation/accept", methods=["POST"])
@blp.doc(security=BEARER, description="Accept an invitation: you take part in the challenge from now on.")
@blp.response(200, ChallengeSchema)
@require_auth()
def accept_invitation(challenge_id: int):
    invitation = _own_invitation_or_404(challenge_id)
    challenge = invitation.challenge
    challenge.invitations.remove(invitation)  # delete-orphan: the invitation row is deleted
    challenge.participants.append(ChallengeParticipant(user_id=g.user.id))
    db.session.commit()
    return _to_dict(challenge)


@blp.route("/<int:challenge_id>/invitation", methods=["DELETE"])
@blp.doc(security=BEARER, description="Decline an invitation.")
@blp.response(204)
@require_auth()
def decline_invitation(challenge_id: int):
    db.session.delete(_own_invitation_or_404(challenge_id))
    db.session.commit()


@blp.route("/personal", methods=["GET"])
@blp.doc(security=BEARER, description="Your personal weekly goals: 80 % of last week's best session per exercise.")
@blp.response(200, PersonalChallengeSchema)
@require_auth()
def get_personal_challenge():
    return personal_challenge(g.user.id, datetime.now(timezone.utc).date())


@blp.route("/<int:challenge_id>", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, ChallengeSchema)
@require_auth()
def get_challenge(challenge_id: int):
    return _to_dict(_visible_challenge_or_abort(challenge_id))


@blp.route("/<int:challenge_id>/leaderboard", methods=["GET"])
@blp.doc(security=BEARER, description="Workouts per participant in the challenge week; the frontend polls this.")
@blp.response(200, LeaderboardRowSchema(many=True))
@require_auth()
def get_leaderboard(challenge_id: int):
    challenge = _visible_challenge_or_abort(challenge_id)
    start, end = week_bounds(challenge.week_start)
    workout_count = func.count(Workout.id)

    # One query: every participant, LEFT JOINed with their workouts in the challenge week,
    # so participants without workouts still appear with 0.
    rows = db.session.execute(
        db.select(ChallengeParticipant.user_id, _display_name().label("display_name"), workout_count.label("workouts"))
        .select_from(ChallengeParticipant)
        .outerjoin(UserProfile, UserProfile.user_id == ChallengeParticipant.user_id)
        .outerjoin(
            Workout,
            and_(
                Workout.user_id == ChallengeParticipant.user_id,
                Workout.performed_at >= start,
                Workout.performed_at < end,
            ),
        )
        .where(ChallengeParticipant.challenge_id == challenge.id)
        .group_by(ChallengeParticipant.user_id, UserProfile.display_name)
        .order_by(workout_count.desc(), _display_name())
    ).all()

    # Competition ranking: equal scores share a rank, the next rank skips (1, 1, 3).
    result, rank = [], 0
    for position, row in enumerate(rows, start=1):
        if position == 1 or row.workouts != rows[position - 2].workouts:
            rank = position
        result.append({"rank": rank, "user_id": row.user_id, "display_name": row.display_name, "workouts": row.workouts})
    return result


@blp.route("/<int:challenge_id>", methods=["DELETE"])
@blp.doc(security=BEARER, description="Only the creator or an admin may delete a challenge.")
@blp.response(204)
@require_auth()
def delete_challenge(challenge_id: int):
    challenge = db.session.get(Challenge, challenge_id)
    if challenge is None:
        abort(404, message="Challenge not found")
    if challenge.creator_id != g.user.id and "admin" not in g.user.roles:
        abort(403, message="Only the creator or an admin can delete this challenge")
    db.session.delete(challenge)
    db.session.commit()
