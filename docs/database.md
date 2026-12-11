# Database

## Why PostgreSQL

Outlift's data is relational: users are connected by friendships, workouts belong to users, exercise
entries belong to workouts, participants belong to challenges. The important rules are constraints between
rows (a friend pair exists only once, nobody befriends themselves, a workout lasts more than 0 minutes,
deleting a challenge deletes its participants), and the main read queries are aggregates over those
relations (workouts per participant in a week, best exercise volume per week). A relational database
enforces these rules itself and answers these queries in one SQL statement each.

We chose **PostgreSQL 16** because

- it supports everything above (foreign keys with `ON DELETE CASCADE`, unique and check constraints,
  transactions, `GROUP BY` aggregates, time zone aware timestamps, UUID columns);
- Keycloak supports it as its database, so one database server is enough for the whole system;
- one instance can hold several databases, so each service gets its own database without running
  several servers on the small VM;
- it has an official container image and is well documented.

Alternatives we did not choose: a document database such as MongoDB would leave the constraints and the
joins to our code; SQLite cannot be shared by several pods. SQLite is used only in the unit tests (the
schema is kept portable for that, see [Testing](#testing)).

## One database per service

[postgres-init.sql](../charts/outlift/files/postgres-init.sql) creates three databases when the data
directory is empty: `users` (user-service), `challenges` (challenge-service and its worker) and `keycloak`.
A service only connects to its own database. Data the challenge-service needs from the user-service
(display names, accepted friendships) arrives as events and is stored as a copy, see
[architecture.md](architecture.md#communication). The copy can be a moment behind the original; for a
friend leaderboard that is acceptable.

All access goes through SQLAlchemy (ORM and its query builder), which sends parameters separately from
the SQL text.

## Database `users` (user-service)

```mermaid
erDiagram
    users ||--o{ friendships : "sends (requester_id)"
    users ||--o{ friendships : "receives (addressee_id)"
    users ||--o| privacy_consents : "agrees (ON DELETE CASCADE)"
    users {
        uuid id PK "Keycloak user id (sub claim)"
        varchar(50) username UK
        varchar(100) display_name
        timestamptz created_at
    }
    friendships {
        int id PK
        uuid requester_id FK
        uuid addressee_id FK
        enum status "pending or accepted"
        timestamptz created_at
    }
    privacy_consents {
        uuid user_id PK,FK
        varchar(20) version "version of the privacy notice"
        timestamptz accepted_at
    }
```

- `users.id` is Keycloak's user id, so the user-service stores no passwords or login data.
- `friendships` is a friend request that becomes a friendship when its status changes to `accepted`.
  Constraints: `UNIQUE (requester_id, addressee_id)`, `CHECK (requester_id <> addressee_id)`, foreign keys to
  `users` with `ON DELETE CASCADE`. The API also refuses a second request between the same two users in
  either direction with 409 ([friends.py](../services/user-service/app/routes/friends.py)).
- `privacy_consents` records which version of the privacy notice a user agreed to and when (one row per user,
  overwritten when they agree to a newer version), see [privacy-gdpr.md](privacy-gdpr.md#consent).

## Database `challenges` (challenge-service)

```mermaid
erDiagram
    workouts ||--o{ workout_exercises : "has (ON DELETE CASCADE)"
    challenges ||--|{ challenge_participants : "has (ON DELETE CASCADE)"
    challenges ||--o{ challenge_invitations : "has (ON DELETE CASCADE)"
    user_profiles {
        uuid user_id PK "copy, from user.upserted"
        varchar(100) display_name
    }
    friendships {
        uuid user_a PK "copy, smaller id"
        uuid user_b PK "copy, larger id"
    }
    workouts {
        int id PK
        uuid user_id "indexed"
        timestamptz performed_at "indexed"
        varchar(50) type "strength, running, cycling, other"
        int duration_min "CHECK > 0"
        varchar(500) note "nullable"
    }
    workout_exercises {
        int id PK
        int workout_id FK "indexed"
        varchar(20) exercise "squat, bench_press, deadlift, overhead_press, barbell_row, pull_up"
        float weight_kg "0 to 500"
        int sets "1 to 20"
        int reps "1 to 100"
    }
    challenges {
        int id PK
        varchar(100) name
        uuid creator_id "indexed"
        date week_start "a Monday"
        timestamptz created_at
    }
    challenge_participants {
        int challenge_id PK,FK
        uuid user_id PK
        timestamptz joined_at
    }
    challenge_invitations {
        int challenge_id PK,FK
        uuid user_id PK "indexed"
        timestamptz invited_at
    }
```

- `user_profiles` and `friendships` are the copies filled by the worker. A friendship is stored once per
  pair with the smaller id in `user_a`, so "are A and B friends?" is a single primary key lookup.
- User ids in this database have no foreign key to a users table, because the users live in the other
  service's database.
- `workout_exercises` holds the strength exercises of a workout. The ranges in the diagram (0–500 kg,
  1–20 sets, 1–100 reps, at most 10 entries per workout, only for workouts of type `strength`) are checked by
  the API schemas ([schemas.py](../services/challenge-service/app/schemas.py)) before anything is written.
- A new challenge has the creator as its only participant; every invited friend gets a row in
  `challenge_invitations`. Accepting deletes the invitation and adds a participant row, declining deletes the
  invitation. Invitations are a table of their own instead of a status column in `challenge_participants`, so
  the leaderboard query stays unchanged (it only reads participants) and the change needed no migration.
- `challenges.week_start` is always a Monday; weeks run in UTC from Monday 00:00 to the next Monday 00:00
  ([weeks.py](../services/challenge-service/app/weeks.py)).

### The two main queries

- **Friend leaderboard**: one query that LEFT JOINs every participant with their workouts inside the
  challenge week and counts them, so participants without workouts appear with 0
  ([challenges.py](../services/challenge-service/app/routes/challenges.py)). Equal counts share a rank.
- **Personal weekly challenge**: reads the user's exercise entries of last week and of this week and takes
  the best single entry per exercise. Volume = weight × sets × reps (pull-ups: sets × reps). The goal is
  80 % of last week's best entry, rounded up; without an entry last week a fixed starter goal applies
  ([exercises.py](../services/challenge-service/app/exercises.py)). Nothing about the personal challenge is
  stored; it is computed on every request.

## Keycloak's database

Keycloak manages the `keycloak` database itself (accounts, password hashes, sessions, realm settings). Our
services never read it.

## Schema management

Each service creates missing tables at startup with SQLAlchemy's `create_all`. Several gunicorn workers and
two challenge-service replicas start at the same time, so the call runs inside a PostgreSQL advisory lock
(`pg_advisory_xact_lock(7011)`): one process creates the tables, the others wait and then find them.

We use no migration tool. `create_all` adds new tables (this is how `workout_exercises`, `privacy_consents`
and `challenge_invitations` were added) but
never changes existing ones. Adding or changing a column in an existing table would need a manual
`ALTER TABLE` or a migration tool such as Alembic; for this project we accepted that.

## Deleting data

| Event | What is deleted |
| --- | --- |
| A workout is deleted | the workout and its exercise entries |
| A challenge is deleted (by its creator or an admin) | the challenge, its participants and its open invitations |
| A friendship is removed | the friendship row; `friendship.removed` deletes the copy and open invitations between the two |
| An account is deleted | in `users`: the profile, all its friendships and the privacy consent; in Keycloak: the account; via `user.deleted` in `challenges`: the challenges the user created, the user's participations, invitations, workouts, exercise entries, friendship copies and profile copy |

Where the tests run on SQLite, which does not enforce `ON DELETE CASCADE` by default, the code deletes
dependent rows explicitly, so the behaviour is the same in both databases.

## Storage and backups

PostgreSQL runs as a StatefulSet with a 2 GiB persistent volume (the cluster's default storage class, K3s
local-path, on the VM's disk), so data
survives pod restarts and redeployments. **There are no automatic backups**: if the VM's disk is lost, the
data is lost. A Kubernetes CronJob running `pg_dump` to storage outside the VM would be the next step.

## Testing

The unit tests run against an in-memory SQLite database. To make that possible the models use only portable
types (SQLAlchemy `Uuid`, `DateTime(timezone=True)`, `Enum`), and the code does not depend on
PostgreSQL-only behaviour except the advisory lock, which is skipped on SQLite.

## Performance notes

Indexes exist on `workouts.user_id`, `workouts.performed_at`, `workout_exercises.workout_id` and
`challenges.creator_id`. The load test pointed at the workout queries as the next bottleneck when the data
grows; a composite index on `workouts(user_id, performed_at)` is the first improvement we would make
([performance.md](performance.md)).
