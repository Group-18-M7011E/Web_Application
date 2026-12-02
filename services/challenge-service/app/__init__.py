import os

from flask import Flask
from sqlalchemy import text
from flask_smorest import Api

from .auth import JwksVerifier
from .extensions import db
from .routes import challenges, health, workouts


def create_app(config: dict | None = None) -> Flask:
    """Builds the Flask app. Settings come from environment variables; `config` overrides them (tests)."""
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL"),
        # Cluster-internal Keycloak URL, used to download the public keys (JWKS).
        KEYCLOAK_URL=os.environ.get("KEYCLOAK_URL", "http://localhost:8080/auth"),
        KEYCLOAK_REALM=os.environ.get("KEYCLOAK_REALM", "outlift"),
        # Public URL as the browser sees it; must match the "iss" claim of the tokens exactly.
        KEYCLOAK_ISSUER=os.environ.get("KEYCLOAK_ISSUER", "http://localhost:8080/auth/realms/outlift"),
        JWT_AUDIENCE=os.environ.get("JWT_AUDIENCE", "outlift-api"),
        # OpenAPI / Swagger UI (REQ15), served at /api/challenges/docs/
        API_TITLE="Outlift challenge-service",
        API_VERSION="v1",
        OPENAPI_VERSION="3.0.3",
        OPENAPI_URL_PREFIX="/api/challenges/docs",
        OPENAPI_JSON_PATH="openapi.json",
        OPENAPI_SWAGGER_UI_PATH="/",
        OPENAPI_SWAGGER_UI_URL="https://cdn.jsdelivr.net/npm/swagger-ui-dist/",
        API_SPEC_OPTIONS={
            "components": {
                "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}}
            }
        },
    )
    if config:
        app.config.update(config)

    if "JWT_VERIFIER" not in app.config:
        jwks_url = f"{app.config['KEYCLOAK_URL']}/realms/{app.config['KEYCLOAK_REALM']}/protocol/openid-connect/certs"
        app.config["JWT_VERIFIER"] = JwksVerifier(jwks_url, app.config["KEYCLOAK_ISSUER"], app.config["JWT_AUDIENCE"])

    db.init_app(app)
    api = Api(app)
    for blueprint in (health.blp, workouts.blp, challenges.blp):
        api.register_blueprint(blueprint)

    with app.app_context():
        from . import models  # noqa: F401  (registers the tables before create_all)

        create_tables()

    return app


def create_tables() -> None:
    """Creates missing tables at startup (no migration tool; see docs/database.md).

    Several gunicorn workers and pod replicas start at the same time. On PostgreSQL an advisory lock
    lets only one of them create the tables; the others wait and then find the tables already there.
    """
    with db.engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(7011)"))
        db.metadata.create_all(connection)
