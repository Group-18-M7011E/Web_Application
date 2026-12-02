from datetime import datetime, timedelta, timezone

import pytest
from flask import g

from app.auth import require_auth


@pytest.fixture
def protected(app):
    """Adds two routes that exist only in these tests, so the auth decorator is tested on its own."""

    @app.get("/_test/whoami")
    @require_auth()
    def whoami():
        user = g.user
        return {
            "id": str(user.id),
            "username": user.username,
            "display_name": user.display_name,
            "roles": sorted(user.roles),
        }

    @app.get("/_test/admin")
    @require_auth("admin")
    def admin_only():
        return {"ok": True}

    return app.test_client()


def test_health_needs_no_token(client):
    response = client.get("/api/challenges/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_openapi_spec_is_served(client):
    response = client.get("/api/challenges/docs/openapi.json")

    assert response.status_code == 200
    assert response.get_json()["info"]["title"] == "Outlift challenge-service"


def test_valid_token_sets_current_user(protected, make_token, auth_header):
    token = make_token(sub="0b9f3c2e-1111-4a6b-9c1d-2e3f4a5b6c7d", username="alice", name="Alice A")

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.status_code == 200
    assert response.get_json() == {
        "id": "0b9f3c2e-1111-4a6b-9c1d-2e3f4a5b6c7d",
        "username": "alice",
        "display_name": "Alice A",
        "roles": ["user"],
    }


def test_missing_token_returns_401(protected):
    response = protected.get("/_test/whoami")

    assert response.status_code == 401
    assert response.get_json()["code"] == 401


def test_non_bearer_header_returns_401(protected):
    response = protected.get("/_test/whoami", headers={"Authorization": "Basic abc"})

    assert response.status_code == 401


def test_garbage_token_returns_401(protected, auth_header):
    response = protected.get("/_test/whoami", headers=auth_header("not-a-jwt"))

    assert response.status_code == 401


def test_expired_token_returns_401(protected, make_token, auth_header):
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    token = make_token(iat=past, exp=past + timedelta(minutes=5))

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.status_code == 401


def test_wrong_issuer_returns_401(protected, make_token, auth_header):
    token = make_token(iss="http://evil.example/realms/outlift")

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.status_code == 401


def test_wrong_audience_returns_401(protected, make_token, auth_header):
    token = make_token(aud="some-other-api")

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.status_code == 401


def test_token_signed_with_other_key_returns_401(protected, make_token, auth_header, other_keys):
    token = make_token(private_key=other_keys[0])

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.status_code == 401


def test_admin_route_with_user_role_returns_403(protected, make_token, auth_header):
    token = make_token(roles=("user",))

    response = protected.get("/_test/admin", headers=auth_header(token))

    assert response.status_code == 403


def test_admin_route_with_admin_role_passes(protected, make_token, auth_header):
    token = make_token(roles=("user", "admin"))

    response = protected.get("/_test/admin", headers=auth_header(token))

    assert response.status_code == 200


def test_display_name_falls_back_to_username(protected, make_token, auth_header):
    token = make_token(username="bob", name="")

    response = protected.get("/_test/whoami", headers=auth_header(token))

    assert response.get_json()["display_name"] == "bob"
