"""Consent to the privacy notice (GDPR): the frontend asks after login until the current version is accepted."""
from flask import g
from flask_smorest import Blueprint, abort

from ..accounts import own_profile_or_404
from ..auth import require_auth
from ..extensions import db
from ..models import PrivacyConsent, utcnow
from ..privacy import PRIVACY_NOTICE_VERSION
from ..schemas import ConsentAcceptSchema, ConsentSchema

blp = Blueprint("consent", __name__, url_prefix="/api/users", description="Consent to the privacy notice")
BEARER = [{"bearerAuth": []}]


def _status(consent: PrivacyConsent | None) -> dict:
    return {
        "required_version": PRIVACY_NOTICE_VERSION,
        "accepted_version": consent.version if consent else None,
        "accepted_at": consent.accepted_at if consent else None,
        "up_to_date": consent is not None and consent.version == PRIVACY_NOTICE_VERSION,
    }


@blp.route("/me/consent", methods=["GET"])
@blp.doc(security=BEARER, description="Which version of the privacy notice the user agreed to, and when.")
@blp.response(200, ConsentSchema)
@require_auth()
def get_consent():
    user = own_profile_or_404()
    return _status(db.session.get(PrivacyConsent, user.id))


@blp.route("/me/consent", methods=["POST"])
@blp.doc(security=BEARER, description="Agree to the current privacy notice. Only the current version is accepted.")
@blp.arguments(ConsentAcceptSchema)
@blp.response(200, ConsentSchema)
@require_auth()
def accept_consent(data):
    user = own_profile_or_404()
    if data["version"] != PRIVACY_NOTICE_VERSION:
        abort(422, message=f"Only the current privacy notice ({PRIVACY_NOTICE_VERSION}) can be accepted")
    consent = db.session.get(PrivacyConsent, user.id)
    if consent is None:
        consent = PrivacyConsent(user_id=user.id)
        db.session.add(consent)
    consent.version = data["version"]
    consent.accepted_at = utcnow()
    db.session.commit()
    return _status(consent)
