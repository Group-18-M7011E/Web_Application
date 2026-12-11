# Security

This document lists how Outlift protects accounts, data and the infrastructure, and which weaknesses we
know about and accepted. Data protection (GDPR) is in [privacy-gdpr.md](privacy-gdpr.md).

## Authentication: Keycloak and JWT

- **Keycloak 26** owns all accounts (realm `outlift`, [outlift-realm.json](../charts/outlift/files/outlift-realm.json)).
  Our services store no passwords. Self-registration is enabled; Keycloak stores passwords hashed.
- **Login flow.** The SPA uses keycloak-js with the public client `outlift-frontend`: Authorization Code flow
  with PKCE (`S256`), no password ever reaches our code. Allowed redirect URIs are limited to the production
  domain and `http://localhost:5173` for development. keycloak-js keeps the tokens in memory; before every
  API call the SPA refreshes the access token if it expires within 30 seconds
  ([auth.ts](../frontend/src/auth.ts)).
- **Token check in every service** ([auth.py](../services/user-service/app/auth.py), same code in both
  services). The `@require_auth()` decorator
  - requires an `Authorization: Bearer` header (otherwise `401`);
  - verifies the RS256 signature with Keycloak's public key, chosen by the token's key id from the cached JWKS;
  - accepts only the algorithm RS256 (no `none`, no HMAC with a guessed key);
  - checks issuer (`https://group-18-m7011e-ltu.se/auth/realms/outlift`), audience (`outlift-api`) and expiry,
    and requires the claims `exp`, `iat`, `iss`, `aud` and `sub`;
  - answers `401` for any invalid, expired or tampered token.

  Because the public key is enough to check a token, the services do not call Keycloak per request.

## Authorization: roles and ownership

- **Roles.** Realm roles `user` (every new account gets it by default) and `admin`. `@require_auth("admin")`
  protects the admin endpoints (`GET /api/users/`, `DELETE /api/users/{id}`); a normal user gets `403`.
  This is tested in both directions (admin → 200, user → 403).
- **Ownership checks** in the queries themselves: workouts are always selected with
  `user_id = <id from the token>`, so another user's workout answers `404`; only participants (or an admin)
  can read a challenge and its leaderboard (`403` otherwise); only the creator or an admin can delete a
  challenge; only the addressee can accept a friend request; challenges can only invite friends of the
  creator (`422`), and only the invited user can accept or decline their invitation (it is looked up by the
  user id from the token).
- The user id always comes from the verified token (`sub`), never from the request body.

## Input validation

Every request body and query parameter goes through a marshmallow schema before the view runs: types,
lengths (names, notes, usernames), ranges (duration 1–600 min, 0–500 kg, 1–20 sets, 1–100 reps), fixed
value lists (exercise names), at most 10 exercises per workout and 20 participants per challenge, no
workout dates in the future. Invalid input answers `422` and nothing is written. The database adds its
own constraints (unique friend pairs, no self-friendship, duration > 0).

## SQL injection

All database access goes through SQLAlchemy's ORM and query builder, which sends values as bound
parameters, never by building SQL strings. The user search additionally escapes the `LIKE` wildcards
`%` and `_`, so a search for `a_b` cannot match `axb`
([friends.py](../services/user-service/app/routes/friends.py)).

## Cross-site scripting (XSS)

- React escapes every value it renders; the code uses no `dangerouslySetInnerHTML`.
- nginx sends a **Content-Security-Policy** for the SPA
  ([nginx.conf](../frontend/nginx.conf)): `default-src 'self'` (scripts, styles and API calls only from our
  own origin, no inline scripts), `img-src 'self' data:`, `object-src 'none'`, `base-uri 'self'`,
  `form-action 'self'`, `frame-ancestors 'none'` (no embedding in other sites, against clickjacking).
  Even an injected `<script>` would not run.
- Also sent: `X-Content-Type-Options: nosniff` and `Referrer-Policy: strict-origin-when-cross-origin`.
- The APIs only return JSON (`Content-Type: application/json`), never HTML built from user input.

## Cross-site request forgery (CSRF)

The API authenticates with a bearer token in the `Authorization` header, not with cookies. A foreign
website cannot make the browser add that header, so CSRF attacks against the API do not work. Keycloak
protects its own cookie-based login pages itself.

## Transport security

- All traffic from outside goes over HTTPS. Traefik terminates TLS with a Let's Encrypt certificate managed by
  cert-manager ([certificates.md](certificates.md)) and redirects plain HTTP to HTTPS permanently.
- Inside the cluster the pods talk plain HTTP/AMQP/PostgreSQL over the cluster network. All Services are
  `ClusterIP`, so PostgreSQL, RabbitMQ and the service ports are not reachable from the internet; only the
  Ingress is.

## Secrets

- No password or secret is in Git. PostgreSQL, RabbitMQ and Keycloak admin passwords and the client secret
  of `user-service-admin` live in one Kubernetes Secret, `outlift-secrets`, created once by hand with random
  values (`openssl rand -hex 16`, see [README](../README.md#one-time-cluster-setup-secrets)). The Helm chart
  only references it, and the pods get the values as environment variables.
- The realm file contains only the placeholder `${USER_SERVICE_ADMIN_SECRET}`; Keycloak fills it from the
  Secret at import.
- For local development, `.env` files hold the passwords; they are listed in `.gitignore`. The committed
  `.env.example` files contain no values.
- CI uses only the automatic `GITHUB_TOKEN` to push images to GHCR and the new image tag to `main`. The
  workflow's default permission is `contents: read`; only the image job gets `packages: write` and only the
  tag-update job gets `contents: write`.

## Containers and the node

- The service images run as an unprivileged user (UID 10001, `USER` in the Dockerfiles), the frontend uses
  `nginx-unprivileged` on port 8080; the Deployments set `runAsNonRoot: true`, so Kubernetes refuses to start
  them as root.
- Base images are small official images (`python:3.12-slim`, `nginx-unprivileged:alpine`,
  `postgres:16`, `rabbitmq:4-management`, `quay.io/keycloak/keycloak:26.0`).
- **AppArmor stays enforced.** On the VM's Ubuntu 26.04 the containerd default profile blocks signals
  between processes in a container, which made PostgreSQL and RabbitMQ hang. Instead of switching AppArmor
  off (`Unconfined`) we gave these two pods our own profile
  ([deploy/apparmor/outlift-containers](../deploy/apparmor/outlift-containers)): the containerd default
  rules plus `signal`. A container only sees its own processes, so it can still only signal itself;
  everything else (mounts, writes to `/proc` and `/sys`) stays denied.
- Memory limits on every container keep one misbehaving pod from taking the whole VM.

## Account deletion and admin access

Deleting an account removes it in the user-service database, in Keycloak (through the admin API with the
service account of `user-service-admin`, which only has the realm-management roles `manage-users` and
`view-users`) and,
through the `user.deleted` event, in the challenge-service database.

## Known weaknesses (accepted for this project)

| Weakness | Risk | What would fix it |
| --- | --- | --- |
| The realm configures no brute-force detection and no password policy of its own | Online password guessing against Keycloak; weak passwords | Enable brute-force detection and a password policy (length, not username) in the realm |
| The client `outlift-loadtest` allows the password grant (direct access grants) | Passwords can be sent to the token endpoint directly, which bypasses the browser login page | Disable or delete the client when no load test is planned |
| One PostgreSQL user (`outlift`) for all three databases, one RabbitMQ user for both services | A compromised service could read the other services' databases | One database user per service with rights only on its own database |
| No NetworkPolicies | Any pod in the cluster can connect to PostgreSQL and RabbitMQ | NetworkPolicies that allow only the owning services |
| No rate limiting on the APIs | Many requests from one client can slow the system down | Traefik rate-limit middleware |
| No `Strict-Transport-Security` (HSTS) header | A first plain-HTTP request could be intercepted before the redirect | Traefik headers middleware with HSTS |
| Swagger UI loads its JavaScript from `cdn.jsdelivr.net` | The API documentation page trusts a third-party CDN | Serve the Swagger UI files from the service itself |
| Events are published after the commit without an outbox | A lost event leaves the challenge-service copy outdated (integrity, not confidentiality) | Outbox table, see [architecture.md](architecture.md#design-decisions-and-trade-offs) |
| No database backups | Data loss if the VM disk fails | `pg_dump` CronJob to storage outside the VM |
