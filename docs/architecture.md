# Architecture

Outlift is a social gym tracker. Users log workouts (optionally with strength exercises), compete with
friends in weekly challenges, and get a personal weekly goal per exercise based on their own previous week.

This document describes the system on two C4 levels (context and containers), how the parts talk to
each other, and why it is built this way. Data model: [database.md](database.md). Endpoints: [api.md](api.md).
Security: [security.md](security.md).

## Level 1: System context

```mermaid
flowchart LR
    user["<b>User</b><br/>[Person]<br/>Logs workouts, adds friends,<br/>joins challenges"]
    outlift["<b>Outlift</b><br/>[Software system]<br/>Gym tracker with friend challenges<br/>and personal weekly goals"]
    le["<b>Let's Encrypt</b><br/>[External system]<br/>Issues the TLS certificate"]
    gh["<b>GitHub</b><br/>[External system]<br/>Source code, CI (Actions),<br/>container images (GHCR)"]

    user -- "Uses, HTTPS" --> outlift
    outlift -- "Requests and renews certificate<br/>(ACME HTTP-01)" --> le
    outlift -- "Argo CD pulls the Helm chart,<br/>K3s pulls the images" --> gh
```

The whole system runs on one K3s virtual machine provided by LTU and is reachable at
https://group-18-m7011e-ltu.se.

## Level 2: Containers

```mermaid
flowchart TB
    browser["<b>Single-page app</b><br/>[React 19 + TypeScript, Vite]<br/>Runs in the user's browser"]

    subgraph cluster["K3s cluster, namespace myapp"]
        traefik["<b>Ingress</b><br/>[Traefik]<br/>TLS termination, routing by path"]
        frontend["<b>frontend</b><br/>[nginx-unprivileged]<br/>Serves the built SPA files"]
        keycloak["<b>keycloak</b><br/>[Keycloak 26]<br/>Login, registration, issues JWTs"]
        us["<b>user-service</b><br/>[Python, Flask, gunicorn]<br/>Profiles, friendships, search,<br/>data export, account deletion"]
        cs["<b>challenge-service</b> (2 replicas)<br/>[Python, Flask, gunicorn]<br/>Workouts, exercises, friend challenges,<br/>leaderboard, personal weekly challenge"]
        worker["<b>challenge-worker</b><br/>[Python, pika]<br/>Consumes events, updates the<br/>challenge-service's copies"]
        mq[("<b>rabbitmq</b><br/>[RabbitMQ 4]<br/>Topic exchange outlift.events")]
        pg[("<b>postgres</b><br/>[PostgreSQL 16]<br/>Databases users, challenges, keycloak")]
    end

    browser -- "HTTPS" --> traefik
    traefik -- "/" --> frontend
    traefik -- "/auth" --> keycloak
    traefik -- "/api/users" --> us
    traefik -- "/api/workouts, /api/challenges" --> cs
    us -- "SQL (db users)" --> pg
    cs -- "SQL (db challenges)" --> pg
    worker -- "SQL (db challenges)" --> pg
    keycloak -- "SQL (db keycloak)" --> pg
    us -- "publishes events (AMQP)" --> mq
    mq -- "queue challenge-service.events" --> worker
    us -. "public keys (JWKS), admin API<br/>to delete accounts" .-> keycloak
    cs -. "public keys (JWKS)" .-> keycloak
```

| Container | Responsibility | Technology | Kubernetes object |
| --- | --- | --- | --- |
| frontend | Serves the SPA; sends security headers (CSP) | nginx-unprivileged | Deployment + Service |
| keycloak | Accounts, login (Authorization Code + PKCE), roles, signs access tokens | Keycloak 26, realm `outlift` imported from [outlift-realm.json](../charts/outlift/files/outlift-realm.json) | Deployment + Service |
| user-service | Profiles, friend requests and friendships, user search, privacy consent, GDPR export, account deletion, admin endpoints | Flask 3, flask-smorest, SQLAlchemy | Deployment (1 replica) + Service |
| challenge-service | Workouts with exercises, weekly friend challenges with invitations, leaderboard, personal weekly challenge | Flask 3, flask-smorest, SQLAlchemy | Deployment (2 replicas) + Service |
| challenge-worker | Applies events from the user-service to the challenge-service database | Same image as challenge-service, command `python -m app.worker` | Deployment (1 replica) |
| rabbitmq | Delivers events between the services | RabbitMQ 4 (management image) | StatefulSet + Service + volume |
| postgres | One instance, one database per service plus one for Keycloak | PostgreSQL 16 | StatefulSet + Service + volume |

All Services are of type ClusterIP: only Traefik is reachable from outside the cluster. PostgreSQL,
RabbitMQ and the services' internal ports cannot be reached from the internet.

## Communication

**Browser to backend: REST over HTTPS.** The SPA sends JSON requests with the Keycloak access token in
the `Authorization: Bearer` header. Traefik routes by path prefix
([ingress.yaml](../charts/outlift/templates/ingress.yaml)):

| Path | Goes to |
| --- | --- |
| `/` | frontend |
| `/auth` | keycloak |
| `/api/users` | user-service |
| `/api/workouts`, `/api/challenges` | challenge-service |

**Service to service: events over RabbitMQ.** The challenge-service never calls the user-service. It keeps
its own copy of the data it needs from there (display names and accepted friendships), filled by events.
The user-service publishes to the durable topic exchange `outlift.events`; the worker consumes the durable
queue `challenge-service.events`, bound to `user.*` and `friendship.*`.

| Routing key | Published by the user-service when | Payload | What the worker does |
| --- | --- | --- | --- |
| `user.upserted` | a profile is created or updated (`PUT /api/users/me`, after every login) | `user_id`, `display_name` | creates or updates the row in `user_profiles` |
| `friendship.created` | a friend request is accepted | `user_a`, `user_b` (smaller id first) | inserts the pair into its `friendships` copy |
| `friendship.removed` | a friendship is removed | `user_a`, `user_b` | deletes the pair from the copy and open challenge invitations between the two |
| `user.deleted` | an account is deleted (by the user or an admin) | `user_id` | deletes the user's challenges, participations, invitations, workouts with exercises, friendships and profile |

Messages are persistent (`delivery_mode=2`) and the queue is durable, so events published while the worker
is down wait in the queue. The worker acknowledges a message only after the database change is committed;
on a temporary error (for example the database is briefly unreachable) it puts the message back after
5 seconds, and it drops malformed messages instead of retrying them forever
([worker.py](../services/challenge-service/app/worker.py)). All handlers are idempotent (upsert or
delete-if-exists), so a message that is delivered twice does no harm.

**Services to Keycloak.** Both services check access tokens themselves with Keycloak's public keys (JWKS,
downloaded once and cached), so no API request causes a call to Keycloak. Only account deletion calls the
Keycloak admin API, with the service account of the confidential client `user-service-admin`.

## Main flows

1. **First login.** The SPA redirects to Keycloak (Authorization Code + PKCE). After login it calls
   `PUT /api/users/me`; the user-service creates the profile from the token claims and publishes
   `user.upserted`; the worker stores the display name in the challenge-service database. The SPA then asks
   `GET /api/users/me/consent` and shows the privacy notice until the user agrees (`POST /api/users/me/consent`)
   or deletes the account.
2. **Becoming friends.** User A sends a request (`POST /api/users/me/friend-requests`), user B accepts it.
   The user-service publishes `friendship.created`; from then on the challenge-service allows A and B to
   invite each other to challenges (it checks its local copy, no call to the user-service).
3. **Starting a challenge.** A creates a challenge and invites B (`POST /api/challenges`). A takes part right
   away; B sees the invitation (`GET /api/challenges/invitations`) and appears on the leaderboard only after
   accepting it (`POST /api/challenges/{id}/invitation/accept`).
4. **Logging a workout.** `POST /api/workouts` stores the workout and, for strength workouts, up to 10
   exercise entries (weight × sets × reps). The friend leaderboard (`GET /api/challenges/{id}/leaderboard`,
   polled by the SPA every 10 seconds) and the personal challenge (`GET /api/challenges/personal`) are
   computed from these rows on every request.
5. **Deleting an account.** `DELETE /api/users/me` deletes the profile and friendships in the user-service
   database, deletes the Keycloak account and publishes `user.deleted`; the worker then deletes everything
   about the user in the challenge-service database.

## Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Two services split by data ownership (people vs. training) | The smallest split that gives independent services; each team member can explain both | The challenge-service needs copies of user data |
| Events instead of REST calls between the services | The challenge-service keeps working and can be deployed when the user-service is down (loose coupling) | Eventual consistency: a new friendship appears in the challenge-service a moment later |
| Worker as its own Deployment (same image) | API and event processing can be restarted and scaled separately | One more pod |
| Stateless services | Replicas can be added freely; the challenge-service runs 2 replicas because the load test showed it as the bottleneck ([performance.md](performance.md)) | All state is in PostgreSQL |
| One PostgreSQL instance with a database per service | Saves memory on the single VM; each service still owns its database and never reads another one | One instance is a single point of failure |
| Personal challenge computed on request instead of stored | No scheduled job and no extra table; deleting a workout updates the goal automatically | The calculation runs on every dashboard load (small: one user, two weeks) |
| Tables created at startup (`create_all`), no migration tool | Simple to explain and enough for this project | Changing an existing column needs a manual step, see [database.md](database.md) |

**Known limitation: lost events.** The user-service publishes an event right after its database commit,
without an outbox table. If RabbitMQ is unreachable at that moment, the request fails after the commit and
the event is lost, so the challenge-service copy is out of date until the next `user.upserted` (the next
login) or a repeated action. An outbox table with a relay process would fix this; we documented it instead
of building it.

## Deployment and operations

- **GitOps.** A merge to `main` runs the tests and builds three images (`outlift-user-service`,
  `outlift-challenge-service`, `outlift-frontend`) to GHCR; CI writes the new tag into
  [values.yaml](../charts/outlift/values.yaml), and Argo CD (application `myapp`,
  [application.yaml](../argocd/application.yaml)) rolls out the Helm chart [charts/outlift](../charts/outlift).
  Details: [README](../README.md#how-a-change-reaches-the-cluster).
- **Configuration.** Passwords and the client secret are in the Kubernetes Secret `outlift-secrets`, created
  once on the cluster and never committed; the chart only references it.
- **Health.** All components except the worker have readiness and liveness probes (`/api/users/health`,
  `/api/challenges/health`, the frontend's `/`, Keycloak's `/auth/health/*`, `pg_isready`,
  `rabbitmq-diagnostics ping`). Kubernetes restarts a container whose liveness probe fails and only sends
  traffic to ready pods. The worker has no HTTP port; if it crashes, Kubernetes restarts it, and its reconnect
  loop waits for RabbitMQ.
- **Monitoring.** `kubectl -n myapp get pods`, `kubectl -n myapp logs <pod>` (gunicorn access logs, worker
  logs) and `kubectl -n myapp top pods`; the RabbitMQ management UI is reachable with
  `kubectl -n myapp port-forward svc/rabbitmq 15672`.
- **Certificates.** cert-manager renews the Let's Encrypt certificate automatically, see
  [certificates.md](certificates.md).
