from flask_smorest import Blueprint

blp = Blueprint("health", __name__, url_prefix="/api/challenges", description="Liveness/readiness")


@blp.route("/health")
def health():
    # Used by the Kubernetes readiness and liveness probes. No token needed.
    return {"status": "ok"}
