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
from app.models import FriendshipCopy, UserProfile, ordered_pair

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
def app(keys):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "JWT_VERIFIER": StaticKeyVerifier(keys[1], ISSUER, AUDIENCE),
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
def seed_profile(app):
    """Stores a user profile as if the user.upserted event had arrived."""

    def _seed(user_id=None, display_name="Alice"):
        user_id = uuid.UUID(str(user_id)) if user_id else uuid.uuid4()
        with app.app_context():
            db.session.add(UserProfile(user_id=user_id, display_name=display_name))
            db.session.commit()
        return user_id

    return _seed


@pytest.fixture
def seed_friends(app):
    """Stores a friendship as if the friendship.created event had arrived."""

    def _seed(a, b):
        user_a, user_b = ordered_pair(uuid.UUID(str(a)), uuid.UUID(str(b)))
        with app.app_context():
            db.session.add(FriendshipCopy(user_a=user_a, user_b=user_b))
            db.session.commit()

    return _seed
