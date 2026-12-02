# Outlift

Social fitness app for M7011E Design of Dynamic Web Systems (LTU), group 18:
friends log their workouts and compete in weekly challenges.
Live: https://group-18-m7011e-ltu.se

Design: [docs/design/2026-12-02-outlift-app-design.md](docs/design/2026-12-02-outlift-app-design.md)

## Repository layout

```text
services/user-service/   Flask API: profiles, friendships, account deletion (Python, pytest)
frontend/                React + TypeScript (Vite), Dockerfile, nginx config
charts/outlift/          Helm chart: PostgreSQL, RabbitMQ, Keycloak, services, frontend, Ingress
charts/outlift/files/    Keycloak realm and PostgreSQL init script (also used by docker-compose)
argocd/                  Argo CD Application that deploys the Helm chart
.github/workflows/       CI/CD pipeline
docker-compose.yml       Local PostgreSQL, RabbitMQ and Keycloak for development
```

## How a change reaches the cluster

1. Push to `main`.
2. GitHub Actions runs the service tests (with coverage), builds the frontend and lints the Helm chart.
3. If everything passes, it builds the Docker images and pushes them to `ghcr.io/group-18-m7011e/outlift-<component>`, tagged with the commit SHA.
4. It writes that SHA into `charts/outlift/values.yaml` and commits it.
5. Argo CD watches `main`, sees the new image tag and rolls out the new version.

Pushes to other branches and pull requests only run step 2. Nothing is deployed from them.

## One-time cluster setup: AppArmor profile

On Ubuntu 26.04, containerd's default AppArmor profile blocks signals between the processes of a
container, so PostgreSQL and RabbitMQ hang at startup. Their pods use the profile in
[deploy/apparmor/outlift-containers](deploy/apparmor/outlift-containers) instead (same rules, signals allowed).
Install it once on the node; Ubuntu loads it again at every boot:

```bash
scp deploy/apparmor/outlift-containers k3s:/tmp/
ssh -t k3s 'sudo cp /tmp/outlift-containers /etc/apparmor.d/ && sudo apparmor_parser -r -W /etc/apparmor.d/outlift-containers'
```

## One-time cluster setup: secrets

Passwords are never stored in Git. Create them once on the VM (namespace `myapp`):

```bash
kubectl -n myapp create secret generic outlift-secrets \
  --from-literal=postgres-password="$(openssl rand -hex 16)" \
  --from-literal=rabbitmq-password="$(openssl rand -hex 16)" \
  --from-literal=keycloak-admin-password="$(openssl rand -hex 16)" \
  --from-literal=user-service-admin-secret="$(openssl rand -hex 16)"
```

Read a value later, e.g. the Keycloak admin password:
`kubectl -n myapp get secret outlift-secrets -o jsonpath='{.data.keycloak-admin-password}' | base64 -d`

## Run locally

Backing services (PostgreSQL, RabbitMQ, Keycloak at http://localhost:8080/auth):

```bash
for k in POSTGRES_PASSWORD RABBITMQ_PASSWORD KEYCLOAK_ADMIN_PASSWORD USER_SERVICE_ADMIN_SECRET; do echo "$k=$(openssl rand -hex 16)"; done > .env
docker compose up -d
```

user-service (port 5001; macOS AirPlay occupies 5000):

```bash
cd services/user-service
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # fill in the passwords from the root .env
set -a; source .env; set +a
flask --app app run -p 5001
```

Tests with coverage: `pytest --cov=app --cov-report=term-missing`

API documentation (Swagger UI): http://localhost:5001/api/users/docs/

Frontend (forwards `/api/users` to port 5001):

```bash
cd frontend && npm install && npm run dev
```
