# Outlift – application design (2026-12-02)

Status: draft for approval · Authors: Tobias Hanke · Builds on branch `infra/docker-helm-react` (Philipp)

## 1. Intent

Outlift is a social gym tracker: friends log their workouts and compete in weekly challenges.
The goal of this work is to turn the existing deployment scaffold (Flask hello endpoint, React page,
Docker, Helm, GitHub Actions, Argo CD, HTTPS) into a working application that fulfils
**all core requirements REQ1–REQ26 of M7011E (target: grade 3)** before the final report on **17 Dec 2026**.

Every team member is examined individually and must be able to explain the code.
Therefore simplicity and explainability beat cleverness everywhere.

## 2. Goals, non-goals, anti-goals

Goals
- Two backend microservices plus Keycloak, PostgreSQL and RabbitMQ, all deployed with the existing Helm chart and Argo CD.
- Features: login, friends, workout logging, one weekly challenge type between friends, a leaderboard that refreshes.
- Everything REQ1–26 asks for in code, tests and documentation.

Non-goals
- Advanced features for grade 4/5 (Option A–E), scientific evaluation.
- Frontend polish, mobile app, multiple challenge types, real-time push (WebSockets/SSE).
- Mid-term progress report (separate task, due 4 Dec).

Anti-goals (failure even if it "works")
- Code or infrastructure the team cannot explain in the oral exam.
- Secrets (passwords, client secrets) committed to Git.
- Breaking the already working HTTPS/cert-manager setup on the cluster.

## 3. Constraints

- Single K3s VM (`group-18-m7011e-ltu.se`), Traefik ingress, cert-manager with `letsencrypt-prod`. Resource size of the VM is unknown → keep requests small.
- Existing CI: tests + coverage gate, Vite build, Helm lint; on `main` images go to GHCR and the image tag is written into `values.yaml`; Argo CD deploys `charts/outlift` from `main`.
- Language/stack already decided by the team: Python/Flask, React + TypeScript, PostgreSQL, RabbitMQ, Keycloak, K3s + Helm.
- Git: nothing is merged or pushed without Tobias' explicit go.

## 4. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | **2 Flask services** (user-service, challenge-service) + Keycloak + 1 PostgreSQL instance with one database per service + RabbitMQ | Matches the team's `architecture.mmd`, satisfies REQ11/REQ14 with least effort | **Chosen** |
| B | 3 services (users, workouts, challenges/leaderboard) as in the proposal | Cleaner split, but one more service to build, test, deploy and explain; no grade benefit | Rejected |
| C | One Flask app (modular monolith) | Violates REQ11 | Rejected |

Infrastructure components (PostgreSQL, RabbitMQ, Keycloak) are written as **own minimal Helm templates with official images**
instead of Bitnami sub-charts: every line is explainable, and Bitnami's free image catalogue changed in 2025.

## 5. Architecture

```
Browser (React + keycloak-js)
   │ HTTPS (Traefik, Let's Encrypt)
   ├── /                → frontend          (nginx, static files)
   ├── /auth            → keycloak          (login, issues JWT)
   ├── /api/users       → user-service      (Flask)  ── SQL ──> PostgreSQL db "users"
   └── /api/challenges,
       /api/workouts    → challenge-service (Flask)  ── SQL ──> PostgreSQL db "challenges"
                                    ▲
   user-service ── publishes events ──> RabbitMQ ──> challenge-worker (same image as challenge-service)
```

- **JWT validation:** both services verify the Keycloak access token themselves (RS256, public keys from Keycloak's JWKS endpoint, check issuer + expiry + audience). No service calls Keycloak per request.
- **Roles (realm roles):** `user` (default for everyone) and `admin`.
- **Event-driven coupling (REQ14):** the challenge-service never calls the user-service. It keeps a local read-copy of the data it needs (display names, friendships), filled by events. Either service can be restarted or redeployed alone; events wait in the durable queue.
- **challenge-worker:** separate Deployment, same Docker image as challenge-service, different start command (`python -m worker`). Consumes the queue and writes to the challenges database.

### Events (exchange `outlift.events`, type topic, durable; queue `challenge-service.events`, durable)

| Routing key | Published when | Payload | Consumer action |
|---|---|---|---|
| `user.upserted` | profile created/updated | `{user_id, display_name}` | upsert `user_profiles` |
| `friendship.created` | friend request accepted | `{user_a, user_b}` | insert into `friendships` copy |
| `friendship.removed` | friendship deleted | `{user_a, user_b}` | delete from copy |
| `user.deleted` | account deleted | `{user_id}` | delete the user's workouts, participations, profile, friendships |

Consumers are idempotent (upsert / delete-if-exists), so redelivered messages are harmless.
Known limitation (documented, not solved): publishing happens right after the DB commit, without an outbox; if RabbitMQ is down at that moment the event is lost and the request returns an error after the commit.

## 6. Data model

One PostgreSQL instance (StatefulSet, persistent volume via K3s local-path), three databases: `users`, `challenges`, `keycloak`.
Access through SQLAlchemy ORM only (parameterised queries → SQL-injection protection, REQ21). Tables are created at startup with `create_all` (no migration tool; acceptable for this project and documented).

**users DB**
- `users(id UUID PK = Keycloak "sub", username TEXT UNIQUE, display_name TEXT, created_at)`
- `friendships(id PK, requester_id FK users, addressee_id FK users, status ENUM('pending','accepted'), created_at, UNIQUE(requester_id, addressee_id), CHECK requester_id <> addressee_id)`

**challenges DB**
- `user_profiles(user_id UUID PK, display_name)` – event copy
- `friendships(user_a UUID, user_b UUID, PK(user_a, user_b))` – event copy, stored with `user_a < user_b`
- `workouts(id PK, user_id, performed_at TIMESTAMPTZ, type TEXT, duration_min INT CHECK > 0, note TEXT NULL)`
- `challenges(id PK, name, creator_id, week_start DATE (a Monday), created_at)`
- `challenge_participants(challenge_id FK challenges ON DELETE CASCADE, user_id, joined_at, PK(challenge_id, user_id))`

Weeks are computed in UTC (Monday 00:00 to next Monday 00:00). `week_start` must be a Monday of the current or a future week (else 422). *(builder call)*

Leaderboard = for each participant, `COUNT(workouts)` with `performed_at` inside `[week_start, week_start + 7 days)`, ordered descending – one SQL aggregate query.
Justification for PostgreSQL (REQ8) and the schema (REQ9) go into `docs/database.md` with an ER diagram (Mermaid).

## 7. API (REST, JSON, REQ13) and documentation (REQ15)

Built with **flask-smorest** + marshmallow: request validation (→ 422 with error details) and automatic OpenAPI 3 spec + Swagger UI at `/api/users/docs` and `/api/challenges/docs`.

user-service (`/api/users`)
- `PUT /me` – create/update own profile from JWT claims (called by frontend after login) → 200/201
- `GET /me`, `DELETE /me` (deletes DB data, Keycloak account, publishes `user.deleted`) → 204
- `GET /me/export` – all own data as JSON (GDPR right of access)
- `GET /search?q=` – find users by username to add as friend
- `GET /me/friends`, `GET /me/friend-requests`
- `POST /me/friend-requests` `{username}` → 201 / 404 unknown / 409 duplicate / 422 self
- `POST /me/friend-requests/{id}/accept` → 200 / 403 not addressee / 404
- `DELETE /me/friends/{user_id}` → 204 / 404
- admin only: `GET /` (all users), `DELETE /{user_id}` → 403 for normal users

challenge-service (`/api/workouts`, `/api/challenges`)
- `POST /api/workouts`, `GET /api/workouts?week=` (own), `DELETE /api/workouts/{id}` (own only, else 404)
- `POST /api/challenges` `{name, week_start, participant_ids[]}` – participants must be friends of the creator (checked against the local copy) → 201 / 422
- `GET /api/challenges` (those I take part in), `GET /api/challenges/{id}` (participants only → else 403)
- `GET /api/challenges/{id}/leaderboard`
- `DELETE /api/challenges/{id}` – creator or admin → 204 / 403
- both services: `GET /api/<prefix>/health` for probes

Errors are always JSON `{code, status, message, errors?}` with correct status codes (400/401/403/404/409/422).

## 8. Authentication & authorisation (REQ19/20)

- Keycloak 26 (official image `quay.io/keycloak/keycloak`), served under `/auth` on the same domain (`KC_HTTP_RELATIVE_PATH=/auth`, proxy headers `xforwarded`, hostname `https://group-18-m7011e-ltu.se/auth`), database `keycloak` in the shared PostgreSQL.
- Realm `outlift` imported at startup from a JSON file in a ConfigMap (`--import-realm`): roles `user`/`admin`, self-registration on, public client `outlift-frontend` (Authorization Code + PKCE), confidential client `user-service-admin` with service account allowed to delete users (for account deletion), client `outlift-loadtest` with direct access grants for the load test only.
- Frontend uses `keycloak-js`, sends `Authorization: Bearer <token>`, refreshes token before expiry.
- Backend: a small shared module per service (`auth.py`, copied, not a shared package – keeps the services independent) with a `@require_auth(role=None)` decorator. Missing/invalid token → 401, wrong role → 403.

## 9. Frontend (REQ3, minimal)

React + TypeScript + Vite (existing). Pages: Dashboard (my workouts this week + log form), Friends (search, requests, list), Challenges (list, create), Challenge detail (leaderboard, refreshes every 10 s by polling), Account (export, delete). Simple react-router, plain CSS, no UI library.
XSS protection (REQ21): React escapes output; no `dangerouslySetInnerHTML`; nginx sends a Content-Security-Policy header; server-side length/format validation.

## 10. Deployment (REQ10/12, REQ22/23)

Repository layout after the change:
```
services/user-service/        app/, tests/, Dockerfile, requirements*.txt
services/challenge-service/   app/, worker.py, tests/, Dockerfile, requirements*.txt
frontend/
charts/outlift/templates/     postgres, rabbitmq, keycloak (+ realm ConfigMap),
                              user-service, challenge-service, challenge-worker, frontend, ingress
loadtest/                     locustfile.py, README
docs/                         architecture.md (C4), database.md, api.md, security.md,
                              certificates.md, privacy-gdpr.md, ethics.md, performance.md
docker-compose.yml            local dev: postgres, rabbitmq, keycloak, both services
```
The old `backend/` folder is removed (its hello/health code is superseded).

- Ingress gets the extra paths `/auth`, `/api/users`, `/api/challenges`, `/api/workouts`; TLS, issuer, secret name and the HTTPS redirect stay unchanged.
- **Secrets** (Postgres passwords, Keycloak admin password, `user-service-admin` client secret, RabbitMQ password) are **not in Git**. They live in one Kubernetes Secret `outlift-secrets` that is created once by hand with `kubectl create secret` (command documented in README); the chart only references it.
- CI: the `backend-tests` job becomes a matrix over both services (each with `--cov-fail-under=50`), `publish-images` builds `user-service`, `challenge-service`, `frontend`; `update-image-tag` writes all tags.
- Probes on every Deployment; PostgreSQL/RabbitMQ/Keycloak with readiness probes. "Monitoring" for grade 3 = probes + `kubectl` logs/top, plus RabbitMQ management UI via port-forward; described in docs.

## 11. Testing (REQ5/REQ7)

- pytest per service against SQLite in-memory (schema is kept portable) with a test RSA key pair: tests mint their own JWTs and the JWKS lookup is replaced by the test public key. The RabbitMQ publisher is replaced by a fake that records events.
- Per service at least: 401 without token, 403 wrong role/not owner, 404, 409/422 validation – well above "2 failure cases".
- Worker: event handler functions are unit-tested directly (no broker).
- Target ≥ 60 % coverage per service (gate stays at 50 %).

## 12. Load testing (REQ17/18)

Locust script in `loadtest/`: virtual users get a token from Keycloak (`outlift-loadtest` client, pre-created test users), then log workouts and poll leaderboards. Run against the live cluster at a few user counts; results (RPS, p95 latency, errors) and bottleneck analysis (e.g. gunicorn workers, DB, Keycloak) written to `docs/performance.md`.

## 13. Documentation (REQ16, 21, 23–26)

Mermaid C4 context + container diagram in `docs/architecture.md` (reusing the team's `architecture.mmd`), plus the docs listed in §10. GDPR doc covers data minimisation (only username, display name, workouts), legal basis/consent at registration, right of access (`/me/export`), right to erasure (`DELETE /me` propagates via `user.deleted`), retention. Ethics doc covers social comparison pressure, visibility of fitness data only to accepted friends, and misuse risks.

## 14. Left to the builder

Exact library versions, file layout inside `app/`, CSS, test case details, Helm template details (resource values, probe timings), Locust scenario weights.

## 15. Risks

- Cluster memory: Keycloak needs roughly 0.5–1 GiB. If the VM is too small, reduce Keycloak heap / replicas.
- Switching Argo CD to a chart with stateful components: first deploy must be watched manually.
- Lost events without outbox (accepted, documented).
