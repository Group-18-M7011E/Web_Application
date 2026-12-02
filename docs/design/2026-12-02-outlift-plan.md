# Outlift Application Implementation Plan

**Goal:** Turn the deployment scaffold into the Outlift app (login, friends, workouts, weekly challenges, leaderboard) that meets M7011E REQ1–26.

**Architecture:** Two Flask services (user-service, challenge-service + challenge-worker) behind Traefik, Keycloak for JWT auth, one PostgreSQL with a database per service, RabbitMQ topic exchange for user/friendship events; all deployed by the existing Helm chart via Argo CD.

**Tech Stack:** Python 3.12, Flask 3, flask-smorest + marshmallow, Flask-SQLAlchemy 3 / SQLAlchemy 2, PyJWT[crypto], pika, requests, gunicorn, pytest + pytest-cov; React 19 + TypeScript + Vite, keycloak-js, react-router; PostgreSQL 16, RabbitMQ 3 (management), Keycloak 26; Helm 3; Locust.

**Spec:** `docs/design/2026-12-02-outlift-app-design.md`

## Global Constraints

- Python deps pinned with `==` in `requirements.txt` / `requirements-dev.txt` (versions = latest at install time).
- No secret value in Git. Realm JSON uses `${ENV}` placeholders; Helm reads secrets from Secret `outlift-secrets`.
- Every endpoint is under `/api/users`, `/api/workouts` or `/api/challenges`; health at `/api/users/health` and `/api/challenges/health`.
- Error body is flask-smorest's default `{code, status, message, errors?}`; 401 missing/invalid token, 403 wrong role/not allowed, 404, 409 conflict, 422 validation.
- JWT: RS256, `iss` = `KEYCLOAK_ISSUER` (public URL `https://group-18-m7011e-ltu.se/auth/realms/outlift`), `aud` contains `outlift-api`; JWKS fetched from `KEYCLOAK_URL` (cluster-internal).
- Events: exchange `outlift.events` (topic, durable); queue `challenge-service.events` (durable) bound to `user.*` and `friendship.*`; JSON payloads exactly as in spec §5.
- Weeks are UTC, Monday 00:00 → next Monday 00:00.
- Tests run against SQLite in-memory; no Postgres-only SQL in app code.
- Coverage gate `--cov-fail-under=50` per service in CI.
- Code comments in English, short, explaining *why* (team must explain it in the oral exam).
- Commits only after Tobias says so; nothing is pushed or merged without his explicit go.

## Review Focus

1. Reverse friend request while one is pending (B→A when A→B pending) → 409, not a second row. (Task 4)
2. Workout with `performed_at` in the future → 422. (Task 6)
3. Participant with zero workouts appears on the leaderboard with score 0. (Task 7)
4. `user.deleted` for a challenge creator → their challenges are deleted, other participants' workouts untouched. (Task 8)
5. User search with `%` or `_` in the query → treated literally, no 500. (Task 4)

## File Structure

```
docker-compose.yml                         local Postgres, RabbitMQ, Keycloak
dev/postgres-init.sql                      creates DBs users, challenges, keycloak
charts/outlift/files/outlift-realm.json    Keycloak realm (used by compose AND Helm)
services/user-service/
  app/__init__.py      create_app(config) – wiring
  app/extensions.py    db, api
  app/auth.py          verifiers, CurrentUser, require_auth
  app/events.py        RabbitPublisher, FakePublisher
  app/identity.py      KeycloakAdmin, FakeIdentityAdmin
  app/models.py        User, Friendship
  app/schemas.py       marshmallow schemas
  app/routes/profile.py, app/routes/friends.py, app/routes/admin.py, app/routes/health.py
  tests/conftest.py, tests/test_*.py
  Dockerfile, requirements.txt, requirements-dev.txt, pytest.ini, .dockerignore
services/challenge-service/
  app/__init__.py, extensions.py, auth.py (copy of user-service), models.py, schemas.py
  app/weeks.py         week_bounds()
  app/events.py        handle_event()
  app/routes/workouts.py, app/routes/challenges.py, app/routes/health.py
  worker.py            RabbitMQ consumer loop
  tests/...
charts/outlift/templates/  postgres.yaml, rabbitmq.yaml, keycloak.yaml, user-service.yaml,
                           challenge-service.yaml, challenge-worker.yaml, frontend.yaml, ingress.yaml
frontend/src/  auth.ts, api.ts, App.tsx, pages/{Dashboard,Friends,Challenges,ChallengeDetail,Account}.tsx
loadtest/      locustfile.py, create_users.py, README.md
docs/          architecture.md, database.md, api.md, security.md, certificates.md,
               privacy-gdpr.md, ethics.md, performance.md
```
Removed: `backend/` (Task 9).

---

### Task 0: Branch

- [ ] **Step 1:** `git switch -c feature/outlift-app` from `infra/docker-helm-react`.
- [ ] **Step 2:** `git status` shows the new branch, clean tree apart from `docs/design/`.

### Task 1: Local infrastructure + Keycloak realm

**Files:** Create `docker-compose.yml`, `dev/postgres-init.sql`, `charts/outlift/files/outlift-realm.json`, `.env.example`; Modify `.gitignore` (add `.env`).

**Interfaces – Produces:**
- Local URLs: Postgres `localhost:5432` (user `outlift`), RabbitMQ `amqp://outlift:<pw>@localhost:5672/` + UI `localhost:15672`, Keycloak `http://localhost:8080/auth`.
- Realm `outlift`: realm roles `user` (default role) and `admin`; `registrationAllowed: true`; client scope `outlift-api-audience` with audience mapper `included.custom.audience=outlift-api`, default scope of all clients below; clients:
  - `outlift-frontend` public, standard flow, PKCE S256, redirect URIs `https://group-18-m7011e-ltu.se/*`, `http://localhost:5173/*`, web origins same.
  - `user-service-admin` confidential, service accounts on, secret `${USER_SERVICE_ADMIN_SECRET}`, service-account role `realm-management/manage-users`.
  - `outlift-loadtest` public, direct access grants on, standard flow off.
- `.env.example` lists `POSTGRES_PASSWORD, RABBITMQ_PASSWORD, KEYCLOAK_ADMIN_PASSWORD, USER_SERVICE_ADMIN_SECRET`.

- [ ] **Step 1:** Write compose: `postgres:16` (init SQL mounted to `/docker-entrypoint-initdb.d`), `rabbitmq:3-management`, `quay.io/keycloak/keycloak:26.x` running `start-dev --import-realm` with `KC_HTTP_RELATIVE_PATH=/auth`, DB `keycloak` on the postgres service, realm file mounted to `/opt/keycloak/data/import/`.
- [ ] **Step 2:** Tobias: `cp .env.example .env`, fill values, `docker compose up -d`.
- [ ] **Step 3:** Verify: `http://localhost:8080/auth/realms/outlift/.well-known/openid-configuration` returns JSON; register a user on `http://localhost:8080/auth/realms/outlift/account` works; `http://localhost:15672` login works.
- [ ] **Step 4:** Commit `chore: local dev stack and Keycloak realm`.

### Task 2: user-service skeleton, auth, health

**Files:** Create `services/user-service/{app/__init__.py, app/extensions.py, app/auth.py, app/events.py, app/identity.py, app/routes/health.py, requirements*.txt, pytest.ini, tests/conftest.py, tests/test_auth.py}`.

**Interfaces – Produces:**
- `create_app(config: dict | None = None) -> Flask`; reads env `DATABASE_URL, KEYCLOAK_URL, KEYCLOAK_ISSUER, JWT_AUDIENCE, RABBITMQ_URL, KEYCLOAK_ADMIN_CLIENT_ID, KEYCLOAK_ADMIN_CLIENT_SECRET` unless overridden by `config`. Keys `JWT_VERIFIER`, `EVENT_PUBLISHER`, `IDENTITY_ADMIN` in `config` replace the real objects. Calls `db.create_all()`. flask-smorest config: `API_TITLE="Outlift user-service"`, `API_VERSION="v1"`, `OPENAPI_VERSION="3.0.3"`, `OPENAPI_URL_PREFIX="/api/users/docs"`, `OPENAPI_SWAGGER_UI_PATH="/"`, Swagger UI from jsDelivr CDN; JWT documented as `bearerAuth` security scheme.
- `auth.CurrentUser` dataclass `(id: uuid.UUID, username: str, display_name: str, roles: frozenset[str])`, built from claims `sub`, `preferred_username`, `name` (fallback username), `realm_access.roles`.
- `auth.JwksVerifier(jwks_url: str, issuer: str, audience: str)` (uses `jwt.PyJWKClient`) and `auth.StaticKeyVerifier(public_key_pem: str, issuer: str, audience: str)`; both `.decode(token: str) -> dict`, raising `jwt.PyJWTError` on any problem.
- `auth.require_auth(role: str | None = None)` decorator → sets `flask.g.user: CurrentUser`; abort 401 / 403.
- `events.RabbitPublisher(url: str, exchange: str = "outlift.events")`, `events.FakePublisher` (`.events: list[tuple[str, dict]]`); both `.publish(routing_key: str, payload: dict) -> None`. Rabbit version opens a connection per publish (simple; fine at this load), declares the exchange, `delivery_mode=2`.
- `identity.KeycloakAdmin(base_url, realm, client_id, client_secret)` and `identity.FakeIdentityAdmin` (`.deleted: list[str]`); both `.delete_user(user_id: str) -> None`.
- Test fixtures in `conftest.py`: `app`, `client`, `publisher` (FakePublisher), `identity` (FakeIdentityAdmin), `make_token(sub=..., username=..., roles=("user",), **overrides) -> str`, `auth_header(token) -> dict`. Key pair generated once per session with `cryptography`.

- [ ] **Step 1: Failing tests** in `tests/test_auth.py`:
  - `test_health_needs_no_token`: GET `/api/users/health` → 200 `{"status": "ok"}`
  - `test_missing_token_returns_401`: GET `/api/users/me` → 401
  - `test_expired_token_returns_401`: `make_token(exp=past)` → 401
  - `test_wrong_issuer_returns_401`, `test_wrong_audience_returns_401`
  - `test_token_signed_with_other_key_returns_401`
  - `test_admin_route_with_user_role_returns_403`: GET `/api/users/` with roles `("user",)` → 403
- [ ] **Step 2:** `cd services/user-service && pytest -v` → fail (import errors).
- [ ] **Step 3:** Implement the interfaces above; stub `GET /me` and `GET /` just enough to carry the decorator (real logic in Task 3).
- [ ] **Step 4:** `pytest -v` → all pass.
- [ ] **Step 5:** Commit `feat(user-service): app skeleton with JWT auth`.

### Task 3: Profiles, export, account deletion, admin

**Files:** Create `app/models.py`, `app/schemas.py`, `app/routes/profile.py`, `app/routes/admin.py`, `tests/test_profile.py`, `tests/test_admin.py`.

**Interfaces – Produces:**
- `User(id: Uuid PK, username: str(50) unique, display_name: str(100), created_at)`; `Friendship(id, requester_id FK, addressee_id FK, status Enum("pending","accepted"), created_at)` with `UniqueConstraint(requester_id, addressee_id)` and `CheckConstraint(requester_id != addressee_id)`; FKs `ondelete="CASCADE"`.
- `UserSchema` fields `id, username, display_name, created_at` (dump only).

- [ ] **Step 1: Failing tests:**
  - `test_put_me_creates_profile_and_publishes`: first PUT → 201, body username from token; `publisher.events == [("user.upserted", {"user_id": <sub>, "display_name": <name>})]`
  - `test_put_me_twice_updates_returns_200`
  - `test_get_me_before_put_returns_404`
  - `test_export_contains_profile_and_friendships`
  - `test_delete_me_removes_data_keycloak_and_publishes`: 204; `identity.deleted == [sub]`; last event `("user.deleted", {"user_id": sub})`; GET `/me` → 404
  - `test_admin_lists_users` (role admin → 200 list), `test_admin_deletes_user` (204 + event), `test_admin_delete_unknown_returns_404`
- [ ] **Step 2:** run → fail. **Step 3:** implement; publish only after `db.session.commit()`. **Step 4:** run → pass. **Step 5:** commit `feat(user-service): profiles, export, deletion, admin`.

### Task 4: Friends

**Files:** Create `app/routes/friends.py`, `tests/test_friends.py`.

Endpoints per spec §7. Friendship events carry `{"user_a": min(id1,id2), "user_b": max(id1,id2)}` (string UUIDs).

- [ ] **Step 1: Failing tests:**
  - `test_send_request_returns_201`, `test_request_to_unknown_username_404`, `test_request_to_self_422`, `test_duplicate_request_409`
  - `test_reverse_request_while_pending_409` (Review Focus 1)
  - `test_only_addressee_can_accept_403`, `test_accept_publishes_friendship_created`
  - `test_list_friends_shows_both_directions`
  - `test_remove_friend_publishes_removed_and_204`, `test_remove_non_friend_404`
  - `test_search_escapes_like_wildcards`: users `a_b`, `axb`; `q=a_b` returns only `a_b` (Review Focus 5)
  - `test_search_requires_min_2_chars_422`
- [ ] **Step 2–4:** fail → implement (search: `ilike` with `escape="\\"` after escaping `\ % _`, limit 20, exclude self) → pass.
- [ ] **Step 5:** `pytest --cov=app --cov-report=term-missing` ≥ 60 %. Commit `feat(user-service): friendships and user search`.

### Task 5: challenge-service skeleton, models, week helper

**Files:** Create `services/challenge-service/{app/__init__.py, extensions.py, auth.py (copy), weeks.py, models.py, routes/health.py, requirements*.txt, pytest.ini, tests/conftest.py, tests/test_weeks.py, tests/test_auth.py}`.

**Interfaces – Produces:**
- `create_app(config: dict | None = None) -> Flask` (env `DATABASE_URL, KEYCLOAK_URL, KEYCLOAK_ISSUER, JWT_AUDIENCE`; OpenAPI as Task 2 with prefix `/api/challenges/docs`); same fixtures as Task 2 minus publisher/identity, plus `seed_profile(user_id, name)` and `seed_friends(a, b)` helpers.
- `weeks.week_bounds(d: date) -> tuple[datetime, datetime]` (UTC-aware Monday 00:00 of `d`'s week, +7 days); `weeks.is_monday(d: date) -> bool`.
- Models: `UserProfile(user_id PK, display_name)`, `FriendshipCopy(user_a, user_b PK both)`, `Workout(id, user_id, performed_at DateTime(tz), type str(50), duration_min int, note str(500)|None)`, `Challenge(id, name str(100), creator_id, week_start Date, created_at)`, `ChallengeParticipant(challenge_id FK cascade, user_id, joined_at, PK both)`; `Challenge.participants` relationship with `cascade="all, delete-orphan"`.
- `models.are_friends(a: UUID, b: UUID) -> bool`.

- [ ] **Step 1: Failing tests:** `test_week_bounds_sunday_belongs_to_previous_monday` (2026-12-06 → 2026-11-30..2026-12-07), `test_week_bounds_monday_start`, health 200, missing token on `/api/workouts` → 401.
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** commit `feat(challenge-service): skeleton, models, week helper`.

### Task 6: Workouts

**Files:** Create `app/schemas.py` (WorkoutIn/Out), `app/routes/workouts.py`, `tests/test_workouts.py`.

Validation: `type` 1–50 chars, `duration_min` 1–600, `note` ≤ 500, `performed_at` optional (default now), not in the future (+1 min tolerance).

- [ ] **Step 1: Failing tests:** `test_log_workout_201`, `test_list_returns_only_own_workouts`, `test_list_filters_by_week_param` (`?week=2026-11-30`), `test_negative_duration_422`, `test_future_workout_422` (Review Focus 2), `test_delete_others_workout_404`, `test_delete_own_204`.
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** commit `feat(challenge-service): workouts`.

### Task 7: Challenges and leaderboard

**Files:** Create `app/routes/challenges.py`, extend `schemas.py`, `tests/test_challenges.py`.

Leaderboard row: `{user_id, display_name, workouts: int, rank: int}`; computed with one query: participants LEFT OUTER JOIN workouts (on user_id and performed_at in week bounds) GROUP BY user, ORDER BY count desc, display_name asc. Creator is always added as participant.

- [ ] **Step 1: Failing tests:**
  - `test_create_with_friends_201_and_creator_included`
  - `test_create_with_non_friend_422`, `test_week_start_not_monday_422`, `test_week_start_in_past_week_422`
  - `test_list_only_my_challenges`, `test_get_as_non_participant_403`, `test_get_unknown_404`
  - `test_leaderboard_counts_only_workouts_in_week`
  - `test_leaderboard_includes_zero_workout_participant` (Review Focus 3)
  - `test_delete_by_non_creator_403`, `test_delete_by_admin_204`
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** coverage ≥ 60 %; commit `feat(challenge-service): challenges and leaderboard`.

### Task 8: Event handling + worker

**Files:** Create `app/events.py`, `worker.py`, `tests/test_events.py`.

**Interfaces:**
- `events.handle_event(routing_key: str, payload: dict) -> None` (uses `db.session`, commits; raises `ValueError` for unknown key or malformed payload).
- `worker.main() -> None`: creates app (for DB config), connects with `pika.BlockingConnection`, declares exchange/queue/bindings (Global Constraints), `basic_qos(prefetch_count=10)`, consumes; on success `basic_ack`; on `ValueError`/`KeyError`/JSON error log + `basic_ack` (poison message dropped); other exceptions log, sleep 5 s, `basic_nack(requeue=True)`. Reconnect loop with 5 s backoff when RabbitMQ is unreachable.

- [ ] **Step 1: Failing tests:** `test_user_upserted_creates_then_updates_profile`, `test_upsert_is_idempotent`, `test_friendship_created_and_removed`, `test_user_deleted_removes_workouts_participations_profile_friendships`, `test_user_deleted_deletes_challenges_created_by_user` (Review Focus 4), `test_unknown_routing_key_raises_value_error`.
- [ ] **Step 2–4:** fail → implement → pass. **Step 5:** manual check with compose stack: run user-service (`flask --app app run -p 5001`) and `python worker.py`; PUT `/api/users/me` with a real token → row in `challenges.user_profiles`. Commit `feat(challenge-service): event worker`.

### Task 9: Containers and CI

**Files:** Create `services/*/Dockerfile`, `services/*/.dockerignore`; Delete `backend/`; Modify `.github/workflows/ci.yml`, `README.md`.

- Dockerfiles follow Philipp's `backend/Dockerfile` (python:3.12-slim, non-root UID 10001, gunicorn on 5000, copy `app/` and for challenge-service `worker.py`).
- CI: `backend-tests` → `service-tests` with `matrix.service: [user-service, challenge-service]`, `working-directory: services/${{ matrix.service }}`; `publish-images` matrix `[user-service, challenge-service, frontend]` with context `services/<name>` or `frontend`, image `outlift-<name>`; `update-image-tag` writes `.userService.image.tag`, `.challengeService.image.tag`, `.frontend.image.tag`.
- README: new layout, local run with compose, secret creation command.

- [ ] **Step 1:** Tobias: `docker build services/user-service` and `docker build services/challenge-service` succeed.
- [ ] **Step 2:** Commit `build: service images and CI matrix`.

### Task 10: Helm chart

**Files:** Create templates `postgres.yaml, rabbitmq.yaml, keycloak.yaml, user-service.yaml, challenge-service.yaml, challenge-worker.yaml`; Modify `ingress.yaml`, `values.yaml`, `frontend.yaml`; Delete `templates/backend.yaml`.

- Postgres: StatefulSet 1 replica, PVC 2Gi, init SQL from ConfigMap, Service `postgres`, readiness `pg_isready`.
- RabbitMQ: StatefulSet 1 replica with 1Gi PVC (durable queues keep waiting events across pod restarts), Service `rabbitmq` ports 5672/15672 (15672 not in Ingress).
- Keycloak: Deployment `start --import-realm --optimized=false`, env `KC_DB=postgres`, `KC_HTTP_RELATIVE_PATH=/auth`, `KC_PROXY_HEADERS=xforwarded`, `KC_HOSTNAME=https://<domain>/auth`, `KC_HTTP_ENABLED=true`, `KC_HEALTH_ENABLED=true`; realm ConfigMap from `.Files.Get "files/outlift-realm.json"`; requests 256Mi / limit 768Mi, `JAVA_OPTS_KC_HEAP=-XX:MaxRAMPercentage=70`.
- Services/worker: env from values + `secretKeyRef` into `outlift-secrets` (keys `postgres-password, rabbitmq-password, keycloak-admin-password, user-service-admin-secret`); probes on `/api/<prefix>/health`; worker without Service/probes.
- Ingress paths: `/auth` → keycloak:8080, `/api/users` → user-service, `/api/workouts` and `/api/challenges` → challenge-service, `/` → frontend. Name, TLS secret, issuer, redirect middleware unchanged.

- [ ] **Step 1:** `helm lint charts/outlift` and `helm template outlift charts/outlift --namespace myapp` without errors (Tobias locally, or CI on PR).
- [ ] **Step 2:** Commit `deploy: helm templates for all components`.

### Task 11: Frontend

**Files:** Create `src/auth.ts, src/api.ts, src/pages/*.tsx`; Modify `App.tsx, main.tsx, package.json, vite.config.ts, nginx.conf, index.html`.

**Interfaces:**
- `auth.ts`: `initAuth(): Promise<void>` (keycloak-js `onLoad: 'login-required'`, `pkceMethod: 'S256'`, url `/auth` in prod / `http://localhost:8080/auth` in dev via `import.meta.env.VITE_KEYCLOAK_URL`), `getToken(): Promise<string>` (`updateToken(30)`), `logout()`, `hasRole(r: string): boolean`.
- `api.ts`: `apiFetch<T>(path: string, init?: RequestInit): Promise<T>` adding Bearer token, throwing `ApiError {status, message}`.
- After login App calls `PUT /api/users/me` once.
- Vite proxy: `/api/users` → `http://127.0.0.1:5001`, `/api/workouts` and `/api/challenges` → `http://127.0.0.1:5002`.
- nginx adds `Content-Security-Policy: default-src 'self'; connect-src 'self'; frame-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'` (keycloak-js silent check iframe is same origin `/auth`).
- ChallengeDetail polls leaderboard every 10 s and stops polling on unmount.

- [ ] **Step 1:** `npm install keycloak-js react-router`; `npm run build` passes.
- [ ] **Step 2:** Manual: with compose + both services + worker + `npm run dev`: register two users, befriend, create challenge, log workouts, leaderboard changes within 10 s in second browser.
- [ ] **Step 3:** Commit `feat(frontend): Outlift UI with Keycloak login`.

### Task 12: Load test

**Files:** Create `loadtest/create_users.py` (creates `loadtest-user-001…N` via Keycloak admin API with admin credentials from env, then PUT `/api/users/me` for each), `loadtest/locustfile.py`, `loadtest/README.md`, `loadtest/requirements.txt`.

- Locust user: on start password-grant token from `outlift-loadtest`; tasks weighted: GET leaderboard 5, GET workouts 3, POST workout 1; refresh token on 401.
- [ ] **Step 1:** Run locally headless 20 users / 1 min; no failures except intended. **Step 2:** commit `test: locust load test`.

### Task 13: Documentation

**Files:** Create the eight `docs/*.md` files listed in File Structure; Modify `README.md` (links).
- Content per spec §13; `architecture.md` contains Mermaid C4 context + container diagrams; `database.md` Mermaid ER diagram + PostgreSQL justification; `api.md` links to both Swagger UIs and lists events; `certificates.md` describes cert-manager HTTP-01 flow and renewal (30 days before expiry) with diagnostic commands; `architecture.md` also has a short "Operations & monitoring" section (probes, `kubectl logs/top`, RabbitMQ UI via port-forward, Argo CD status); `performance.md` filled after Task 14.
- [ ] **Step 1:** Every REQ1–26 maps to a file/section — add a REQ checklist table to `README.md`. **Step 2:** commit `docs: architecture, security, privacy, ethics`.

### Task 14: Deploy to the cluster (needs Tobias' go + cluster access)

- [ ] **Step 1:** On the VM: `kubectl -n myapp create secret generic outlift-secrets --from-literal=...` (four keys).
- [ ] **Step 2:** Push branch, open PR, CI green; merge to `main` (team decision).
- [ ] **Step 3:** Watch Argo CD sync: `kubectl -n myapp get pods -w` all Ready; `https://group-18-m7011e-ltu.se/auth/realms/outlift` reachable; full user flow works on the live site.
- [ ] **Step 4:** Run Locust against live site at 10/50/100 users; write `docs/performance.md`.
