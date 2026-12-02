"""JWT authentication against Keycloak.

Keycloak signs every access token with its private key (RS256). We only need Keycloak's public
keys to check that a token is genuine, so no request to Keycloak is needed per API call.
"""
import uuid
from dataclasses import dataclass
from functools import wraps

import jwt
from flask import current_app, g, request
from flask_smorest import abort

ALGORITHMS = ["RS256"]
# A token without these claims is rejected, even if the signature is valid.
REQUIRED_CLAIMS = ["exp", "iat", "iss", "aud", "sub"]


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    username: str
    display_name: str
    roles: frozenset[str]

    @classmethod
    def from_claims(cls, claims: dict) -> "CurrentUser":
        username = claims["preferred_username"]
        return cls(
            id=uuid.UUID(claims["sub"]),
            username=username,
            display_name=claims.get("name") or username,
            roles=frozenset(claims.get("realm_access", {}).get("roles", [])),
        )


class StaticKeyVerifier:
    """Checks tokens against one fixed public key (used in tests)."""

    def __init__(self, public_key_pem: str | bytes, issuer: str, audience: str):
        self._key = public_key_pem
        self._issuer = issuer
        self._audience = audience

    def decode(self, token: str) -> dict:
        return _decode(token, self._key, self._issuer, self._audience)


class JwksVerifier:
    """Checks tokens against Keycloak's public keys, downloaded from its JWKS endpoint and cached."""

    def __init__(self, jwks_url: str, issuer: str, audience: str):
        self._jwks = jwt.PyJWKClient(jwks_url, cache_keys=True)
        self._issuer = issuer
        self._audience = audience

    def decode(self, token: str) -> dict:
        # The token header names the key id ("kid"); PyJWKClient picks the matching public key.
        key = self._jwks.get_signing_key_from_jwt(token).key
        return _decode(token, key, self._issuer, self._audience)


def _decode(token, key, issuer, audience) -> dict:
    # Raises a jwt.PyJWTError subclass for a wrong signature, issuer, audience or an expired token.
    return jwt.decode(
        token,
        key,
        algorithms=ALGORITHMS,
        issuer=issuer,
        audience=audience,
        options={"require": REQUIRED_CLAIMS},
    )


def require_auth(role: str | None = None):
    """Decorator: the request needs a valid bearer token (401 otherwise) and, if given, the role (403 otherwise).

    The logged-in user is available as flask.g.user inside the view.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            scheme, _, token = request.headers.get("Authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not token:
                abort(401, message="Missing bearer token")
            try:
                claims = current_app.config["JWT_VERIFIER"].decode(token)
                g.user = CurrentUser.from_claims(claims)
            except (jwt.PyJWTError, KeyError, ValueError):
                abort(401, message="Invalid or expired token")
            if role is not None and role not in g.user.roles:
                abort(403, message=f"Requires role '{role}'")
            return view(*args, **kwargs)

        return wrapper

    return decorator
