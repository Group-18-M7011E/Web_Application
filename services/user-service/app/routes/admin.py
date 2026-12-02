import uuid

from flask_smorest import Blueprint, abort

from ..accounts import delete_account
from ..auth import require_auth
from ..extensions import db
from ..models import User
from ..schemas import UserSchema

blp = Blueprint("admin", __name__, url_prefix="/api/users", description="Administration (role admin)")
BEARER = [{"bearerAuth": []}]


@blp.route("/", methods=["GET"])
@blp.doc(security=BEARER)
@blp.response(200, UserSchema(many=True))
@require_auth("admin")
def list_users():
    return db.session.scalars(db.select(User).order_by(User.username)).all()


@blp.route("/<uuid:user_id>", methods=["DELETE"])
@blp.doc(security=BEARER)
@blp.response(204)
@require_auth("admin")
def delete_user(user_id: uuid.UUID):
    if db.session.get(User, user_id) is None:
        abort(404, message="User not found")
    delete_account(user_id)
