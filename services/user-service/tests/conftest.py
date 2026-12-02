"""Shared test fixtures.

The tests never talk to a real Keycloak: they create their own RSA key pair, sign tokens with
the private key and give the app a verifier that only knows the matching public key.
"""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app import create_app
from app.auth import StaticKeyVerifier
from app.extensions import db
from fakes import FakeIdentityAdmin, FakePublisher

ISSUER = "http://test-keycloak/auth/realms/outlift"
AUDIENCE = "outlift-api"


def _key_pair() -> tuple[bytes, bytes]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem, public_pem


@pytest.fixture(scope="session")
def keys():
    return _key_pair()


@pytest.fixture(scope="session")
def other_keys():
    """A second key pair, to sign tokens the app must NOT trust."""
    return _key_pair()


@pytest.fixture
def publisher():
    return FakePublisher()


@pytest.fixture
def identity():
    return FakeIdentityAdmin()


@pytest.fixture
def app(keys, publisher, identity):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "JWT_VERIFIER": StaticKeyVerifier(keys[1], ISSUER, AUDIENCE),
            "EVENT_PUBLISHER": publisher,
            "IDENTITY_ADMIN": identity,
        }
    )
    yield app
    # Close the in-memory database after each test (avoids ResourceWarnings about unclosed connections).
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_token(keys):
    """Returns a function that creates a signed access token like Keycloak would."""

    def _make(sub=None, username="alice", name=None, roles=("user",), private_key=None, **overrides):
        now = datetime.now(timezone.utc)
        claims = {
            "sub": str(sub or uuid.uuid4()),
            "preferred_username": username,
            "name": username.title() if name is None else name,
            "realm_access": {"roles": list(roles)},
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        }
        claims.update(overrides)
        return jwt.encode(claims, private_key or keys[0], algorithm="RS256")

    return _make


@pytest.fixture
def auth_header():
    return lambda token: {"Authorization": f"Bearer {token}"}


@pytest.fixture
def register(client, make_token, auth_header):
    """Logs a user in for the first time (PUT /me) and returns (user_id, token)."""

    def _register(username="alice", name=None, roles=("user",)):
        user_id = str(uuid.uuid4())
        token = make_token(sub=user_id, username=username, name=name, roles=roles)
        response = client.put("/api/users/me", headers=auth_header(token))
        assert response.status_code == 201, response.get_json()
        return user_id, token

    return _register
