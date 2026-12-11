import uuid

from flask import current_app, g
from flask_smorest import abort
from sqlalchemy import or_

from . import events
from .extensions import db
from .models import Friendship, PrivacyConsent, User


def delete_account(user_id: uuid.UUID) -> None:
    """Deletes a user everywhere: our database, Keycloak, and (via the user.deleted event) the challenge-service.

    Every step can be repeated safely, so a failed deletion can simply be retried.
    """
    # Friendships and the consent are deleted explicitly instead of relying on ON DELETE CASCADE,
    # so the behaviour is the same in PostgreSQL and in the SQLite test database.
    db.session.execute(
        db.delete(Friendship).where(or_(Friendship.requester_id == user_id, Friendship.addressee_id == user_id))
    )
    db.session.execute(db.delete(PrivacyConsent).where(PrivacyConsent.user_id == user_id))
    db.session.execute(db.delete(User).where(User.id == user_id))
    db.session.commit()

    current_app.config["IDENTITY_ADMIN"].delete_user(str(user_id))
    events.publish("user.deleted", {"user_id": str(user_id)})


def own_profile_or_404() -> User:
    """The logged-in user's profile; 404 if they never called PUT /api/users/me."""
    user = db.session.get(User, g.user.id)
    if user is None:
        abort(404, message="Profile not found. Call PUT /api/users/me after the first login.")
    return user
