# Outlift

Social fitness app for M7011E Design of Dynamic Web Systems (LTU), group 18 (Philipp Majowski,
Luc Alexander Werp, Tobias Hanke): friends log their workouts and compete in weekly challenges, and every
user gets a personal weekly goal per strength exercise based on their own previous week.

Live: https://group-18-m7011e-ltu.se

## Documentation

| Topic | Document |
| --- | --- |
| Architecture (C4 context and containers, events, design decisions, operations) | [docs/architecture.md](docs/architecture.md) |
| Database choice, ER diagrams, schema management | [docs/database.md](docs/database.md) |
| REST API overview (Swagger UI: `/api/users/docs/`, `/api/challenges/docs/`) | [docs/api.md](docs/api.md) |
| Security (authentication, authorization, SQL injection, XSS, secrets, AppArmor, known weaknesses) | [docs/security.md](docs/security.md) |
| TLS certificates and their renewal | [docs/certificates.md](docs/certificates.md) |
| Privacy and GDPR | [docs/privacy-gdpr.md](docs/privacy-gdpr.md) |
| Ethical considerations | [docs/ethics.md](docs/ethics.md) |
| Load test and performance analysis | [docs/performance.md](docs/performance.md) |

## Repository layout

```text
services/user-service/       Flask API: profiles, friendships, search, data export, account deletion (pytest)
services/challenge-service/  Flask API: workouts, exercises, challenges, leaderboard, personal challenge;
                             app/worker.py is the RabbitMQ event worker (pytest)
frontend/                    React + TypeScript (Vite), Dockerfile, nginx config
charts/outlift/              Helm chart: PostgreSQL, RabbitMQ, Keycloak, services, worker, frontend, Ingress
charts/outlift/files/        Keycloak realm and PostgreSQL init script (also used by docker-compose)
argocd/                      Argo CD Application that deploys the Helm chart
deploy/apparmor/             AppArmor profile for the PostgreSQL and RabbitMQ pods
loadtest/                    Locust load test and test-user script
dev/                         Smoke-test scripts against a local stack
docs/                        Documentation (see above)
Report/                      Project proposal, final report (PDF) and 3-minute demo video
.github/workflows/           CI/CD pipeline
docker-compose.yml           Local PostgreSQL, RabbitMQ and Keycloak for development
```

## How a change reaches the cluster

1. Push a branch and open a pull request to `main`.
2. GitHub Actions runs the tests of both services (with coverage, at least 50 %), builds the frontend and
   lints and renders the Helm chart.
3. After the merge to `main`, it builds the Docker images and pushes them to
   `ghcr.io/group-18-m7011e/outlift-<component>`, tagged with the commit SHA.
4. It writes that SHA into `charts/outlift/values.yaml` and commits it (`Deploy images <sha> [skip ci]`).
5. Argo CD watches `main`, sees the new image tag and rolls out the new version.

Pushes to other branches and pull requests only run step 2. Nothing is deployed from them.

Check the deployment on the VM:

```bash
ssh -t k3s 'sudo kubectl -n myapp get pods; sudo kubectl -n argocd get app myapp'
```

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

## Make a user admin

Log in to the Keycloak admin console at https://group-18-m7011e-ltu.se/auth/admin/ with the user `admin`
and the Keycloak admin password from the Secret, switch to the realm `outlift`, open
Users → the user → Role mapping → Assign role, and assign the realm role `admin`. The new role is in the
user's token after their next login.

## Run locally

Backing services (PostgreSQL, RabbitMQ, Keycloak at http://localhost:8080/auth):

```bash
# creates .env with random passwords (the variable names are the ones in .env.example)
for k in POSTGRES_PASSWORD RABBITMQ_PASSWORD KEYCLOAK_ADMIN_PASSWORD USER_SERVICE_ADMIN_SECRET; do echo "$k=$(openssl rand -hex 16)"; done > .env
docker compose up -d
```

Each service has an `.env.example` with placeholders such as `<POSTGRES_PASSWORD>`. Copy it to `.env` in the
same folder and replace the placeholders with the values from the root `.env`. `.env` files are ignored by Git.

user-service (port 5001; macOS AirPlay occupies 5000):

```bash
cd services/user-service
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # fill in the passwords from the root .env
set -a; source .env; set +a
flask --app app run -p 5001
```

challenge-service (port 5002) and its event worker, each in its own terminal:

```bash
cd services/challenge-service
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # fill in the passwords from the root .env
set -a; source .env; set +a
flask --app app run -p 5002      # API
python -m app.worker             # event worker (second terminal, same three setup lines first)
```

Frontend (forwards `/api/users` to port 5001, `/api/workouts` and `/api/challenges` to port 5002):

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173 and register an account on the Keycloak page.

Swagger UI locally: http://localhost:5001/api/users/docs/ and http://localhost:5002/api/challenges/docs/

## Tests

```bash
cd services/user-service && pytest --cov=app --cov-report=term-missing
cd services/challenge-service && pytest --cov=app --cov-report=term-missing
cd frontend && npm run build    # type check and production build
```

The service tests run against an in-memory SQLite database with their own RSA key pair for tokens and a
fake event publisher, so they need no running PostgreSQL, Keycloak or RabbitMQ.

## Requirements checklist (M7011E REQ1–REQ26)

| REQ | Requirement (short) | Where it is met |
| --- | --- | --- |
| REQ1 | Approved project proposal | Proposal presented in the design seminar and approved ([Report/Project18_Proposal.pptx](Report/Project18_Proposal.pptx)); changes since then are listed in the mid-term report |
| REQ2 | At least two types of dynamic behaviour | User-specific content (own workouts, friends, challenges, personal goals); real-time data: the leaderboard refreshes every 10 s while friends log workouts ([ChallengeDetail.tsx](frontend/src/pages/ChallengeDetail.tsx)); adaptive goals computed from the user's previous week ([exercises.py](services/challenge-service/app/exercises.py)). See [architecture.md](docs/architecture.md#main-flows) |
| REQ3 | Frontend with a modern framework | React 19 + TypeScript (Vite): [frontend/](frontend/) |
| REQ4 | Backend API in Node.js, Python, Rust or Go | Python (Flask, flask-smorest): [services/](services/) |
| REQ5 | At least 50 % backend coverage | CI runs `pytest --cov-fail-under=50` for each service ([ci.yml](.github/workflows/ci.yml)); see [Tests](#tests) |
| REQ6 | GitHub Actions CI and Argo CD GitOps | [ci.yml](.github/workflows/ci.yml), [argocd/application.yaml](argocd/application.yaml), [How a change reaches the cluster](#how-a-change-reaches-the-cluster) |
| REQ7 | At least 2 endpoint failure tests per service | Both services: missing, expired, tampered or wrong-audience token → 401, wrong role → 403 ([user-service tests](services/user-service/tests/test_auth.py), [challenge-service tests](services/challenge-service/tests/test_auth.py)); plus 404/409/422 cases, e.g. friend request to yourself → 422, challenge with a non-friend → 422, invalid exercise → 422 |
| REQ8 | Suitable database with justification | PostgreSQL 16: [database.md](docs/database.md#why-postgresql) |
| REQ9 | Documented schema with relationships | ER diagrams and constraints: [database.md](docs/database.md) |
| REQ10 | Docker containerization | [user-service](services/user-service/Dockerfile), [challenge-service](services/challenge-service/Dockerfile), [frontend](frontend/Dockerfile) |
| REQ11 | Microservices architecture | user-service, challenge-service (+ worker): [architecture.md](docs/architecture.md) |
| REQ12 | Kubernetes deployment of all components with Helm | [charts/outlift](charts/outlift): PostgreSQL, RabbitMQ, Keycloak, both services, worker, frontend, Ingress |
| REQ13 | RESTful API with proper methods and status codes | [api.md](docs/api.md) |
| REQ14 | Loosely coupled services, event-driven with a message queue | RabbitMQ events, the challenge-service never calls the user-service: [architecture.md](docs/architecture.md#communication), [worker.py](services/challenge-service/app/worker.py) |
| REQ15 | API documentation with OpenAPI/Swagger | Swagger UI at [/api/users/docs/](https://group-18-m7011e-ltu.se/api/users/docs/) and [/api/challenges/docs/](https://group-18-m7011e-ltu.se/api/challenges/docs/); overview in [api.md](docs/api.md) |
| REQ16 | C4 architecture diagram and documentation in GitHub | [architecture.md](docs/architecture.md) |
| REQ17 | Performance analysis with load test results and bottleneck | [performance.md](docs/performance.md) |
| REQ18 | Script that generates load | [loadtest/locustfile.py](loadtest/locustfile.py), [loadtest/README.md](loadtest/README.md) |
| REQ19 | Secure authentication with Keycloak (JWT/OAuth 2.0) | Authorization Code + PKCE, RS256 token check in every service: [security.md](docs/security.md#authentication-keycloak-and-jwt) |
| REQ20 | Role-based authorization | Realm roles `user` and `admin`, ownership checks: [security.md](docs/security.md#authorization-roles-and-ownership) |
| REQ21 | Documented protection against SQL injection and XSS | [security.md](docs/security.md#sql-injection), [security.md](docs/security.md#cross-site-scripting-xss) |
| REQ22 | HTTPS everywhere with Let's Encrypt | TLS at the Ingress, HTTP → HTTPS redirect: [ingress.yaml](charts/outlift/templates/ingress.yaml), [certificates.md](docs/certificates.md) |
| REQ23 | Certificate management and automatic renewal documented | [certificates.md](docs/certificates.md) |
| REQ24 | GDPR considerations and privacy measures documented | [privacy-gdpr.md](docs/privacy-gdpr.md) |
| REQ25 | How privacy measures are implemented | Consent screen with stored notice version and time, data minimisation, invitations that must be accepted, complete data export, deletion across all services: [privacy-gdpr.md](docs/privacy-gdpr.md#consent) |
| REQ26 | Ethical analysis | [ethics.md](docs/ethics.md) |
