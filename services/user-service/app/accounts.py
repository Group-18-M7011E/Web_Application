import uuid

from flask import current_app
from sqlalchemy import or_

from . import events
from .extensions import db
from .models import Friendship, User


def delete_account(user_id: uuid.UUID) -> None:
    """Deletes a user everywhere: our database, Keycloak, and (via the user.deleted event) the challenge-service.

    Every step can be repeated safely, so a failed deletion can simply be retried.
    """
    # Friendships are deleted explicitly instead of relying on ON DELETE CASCADE,
    # so the behaviour is the same in PostgreSQL and in the SQLite test database.
    db.session.execute(
        db.delete(Friendship).where(or_(Friendship.requester_id == user_id, Friendship.addressee_id == user_id))
    )
    db.session.execute(db.delete(User).where(User.id == user_id))
    db.session.commit()

    current_app.config["IDENTITY_ADMIN"].delete_user(str(user_id))
    events.publish("user.deleted", {"user_id": str(user_id)})
