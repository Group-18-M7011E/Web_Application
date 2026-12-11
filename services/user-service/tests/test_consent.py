"""Consent to the privacy notice: stored per user with the notice version and the time."""
from app.privacy import PRIVACY_NOTICE_VERSION


def accept(client, auth_header, token, version=PRIVACY_NOTICE_VERSION):
    return client.post("/api/users/me/consent", json={"version": version}, headers=auth_header(token))


def test_new_profile_has_not_consented(client, register, auth_header):
    _, token = register("alice")

    response = client.get("/api/users/me/consent", headers=auth_header(token))

    assert response.status_code == 200
    assert response.get_json() == {
        "required_version": PRIVACY_NOTICE_VERSION,
        "accepted_version": None,
        "accepted_at": None,
        "up_to_date": False,
    }


def test_accepting_current_version_is_stored(client, register, auth_header):
    _, token = register("alice")

    response = accept(client, auth_header, token)

    assert response.status_code == 200
    body = response.get_json()
    assert body["accepted_version"] == PRIVACY_NOTICE_VERSION
    assert body["accepted_at"] is not None
    assert body["up_to_date"] is True
    assert client.get("/api/users/me/consent", headers=auth_header(token)).get_json()["up_to_date"] is True


def test_accepting_twice_keeps_one_consent(client, register, auth_header):
    _, token = register("alice")
    accept(client, auth_header, token)

    response = accept(client, auth_header, token)

    assert response.status_code == 200
    export = client.get("/api/users/me/export", headers=auth_header(token)).get_json()
    assert export["consent"]["version"] == PRIVACY_NOTICE_VERSION


def test_accepting_another_version_returns_422(client, register, auth_header):
    _, token = register("alice")

    response = accept(client, auth_header, token, version="2020-01-01")

    assert response.status_code == 422
    assert client.get("/api/users/me/consent", headers=auth_header(token)).get_json()["up_to_date"] is False


def test_consent_without_profile_returns_404(client, make_token, auth_header):
    token = make_token()

    assert client.get("/api/users/me/consent", headers=auth_header(token)).status_code == 404
    assert accept(client, auth_header, token).status_code == 404


def test_consent_requires_token(client):
    assert client.get("/api/users/me/consent").status_code == 401
    assert client.post("/api/users/me/consent", json={"version": PRIVACY_NOTICE_VERSION}).status_code == 401


def test_export_contains_consent(client, register, auth_header):
    _, token = register("alice")
    before = client.get("/api/users/me/export", headers=auth_header(token)).get_json()
    accept(client, auth_header, token)

    after = client.get("/api/users/me/export", headers=auth_header(token)).get_json()

    assert before["consent"] is None
    assert after["consent"]["version"] == PRIVACY_NOTICE_VERSION
    assert after["consent"]["accepted_at"] is not None


def test_deleting_account_deletes_consent(app, client, register, auth_header):
    _, token = register("alice")
    accept(client, auth_header, token)

    assert client.delete("/api/users/me", headers=auth_header(token)).status_code == 204

    from app.extensions import db
    from app.models import PrivacyConsent

    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(PrivacyConsent)) == 0
