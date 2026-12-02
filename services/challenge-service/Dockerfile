FROM python:3.12-slim

WORKDIR /app

# Install dependencies first so this layer is cached when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --chmod: readable for the unprivileged user below, whatever permissions the files have on the build machine.
COPY --chmod=755 app/ app/

# Run as an unprivileged user. A numeric UID lets Kubernetes verify runAsNonRoot.
RUN useradd --uid 10001 --no-create-home app
USER 10001

EXPOSE 5000
# "app:create_app()": gunicorn calls the app factory once per worker.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "app:create_app()"]
# The challenge-worker Deployment runs this same image with the command: python -m app.worker
