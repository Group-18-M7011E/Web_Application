# API

Both services offer a REST API with JSON bodies. Each service generates an OpenAPI 3 description from its
code (flask-smorest + marshmallow), so the documentation always matches the implementation:

| Service | Swagger UI | OpenAPI JSON |
| --- | --- | --- |
| user-service | https://group-18-m7011e-ltu.se/api/users/docs/ | `/api/users/docs/openapi.json` |
| challenge-service | https://group-18-m7011e-ltu.se/api/challenges/docs/ | `/api/challenges/docs/openapi.json` |

To try an endpoint in Swagger UI, click "Authorize" and paste an access token (for example from the
browser's developer tools, `Authorization` header of any API request).

## Conventions

- **Authentication.** Every endpoint except `/health` needs `Authorization: Bearer <access token>` from
  Keycloak. Missing or invalid token → `401`; valid token without the required role → `403`.
- **Validation.** Request bodies and query parameters are checked against marshmallow schemas; invalid
  input → `422` with the field errors.
- **Errors** are always JSON: `{"code": 404, "status": "Not Found", "message": "...", "errors": {...}}`
  (`errors` only for validation errors).
- **Ownership.** A user only sees and changes their own data. Someone else's workout answers `404` (so the
  API does not reveal which ids exist); a challenge the user does not take part in answers `403`.
- **Times** are ISO 8601 with time zone; weeks are UTC weeks starting on Monday, passed as the Monday's date
  (`2026-12-07`).

## user-service (`/api/users`)

| Method and path | What it does | Responses |
| --- | --- | --- |
| `PUT /me` | Creates or updates the own profile from the token (called after every login); publishes `user.upserted` | 201 created, 200 updated, 409 username belongs to another account |
| `GET /me` | Own profile | 200, 404 no profile yet |
| `GET /me/export` | Everything the user-service stores about the user: profile, friendships and privacy consent | 200 |
| `GET /me/consent` | Which version of the privacy notice the user agreed to, and when; `up_to_date` says whether it is the current one | 200, 404 no profile yet |
| `POST /me/consent` `{version}` | Agrees to the privacy notice; only the current version is accepted | 200, 404, 422 other version |
| `DELETE /me` | Deletes the account everywhere (database, Keycloak, `user.deleted`) | 204 |
| `GET /search?q=` | Other users whose username contains `q` (2–50 characters, case-insensitive, max. 20 results) | 200, 422 |
| `POST /me/friend-requests` `{username}` | Sends a friend request | 201, 404 unknown user, 409 request or friendship exists, 422 own username |
| `GET /me/friend-requests` | Incoming and outgoing pending requests | 200 |
| `POST /me/friend-requests/{id}/accept` | Accepts a request; publishes `friendship.created` | 200, 403 not the addressee, 404, 409 already accepted |
| `DELETE /me/friend-requests/{id}` | Declines (addressee) or withdraws (requester) a pending request | 204, 403 not involved, 404, 409 already friends |
| `GET /me/friends` | Own friends | 200 |
| `DELETE /me/friends/{user_id}` | Removes a friendship; publishes `friendship.removed` | 204, 404 not friends |
| `GET /` | All users (role `admin`) | 200, 403 |
| `DELETE /{user_id}` | Deletes any account (role `admin`) | 204, 403, 404 |
| `GET /health` | Liveness and readiness probe, no token | 200 |

## challenge-service (`/api/workouts`, `/api/challenges`)

| Method and path | What it does | Responses |
| --- | --- | --- |
| `POST /api/workouts` `{type, duration_min, note?, performed_at?, exercises?}` | Logs a workout; `exercises` is a list of `{exercise, weight_kg, sets, reps}`, at most 10, only for `type: "strength"` | 201, 422 |
| `GET /api/workouts?week=` | Own workouts with their exercises, newest first; without `week` all own workouts | 200 |
| `DELETE /api/workouts/{id}` | Deletes an own workout and its exercises | 204, 404 not found or not own |
| `POST /api/challenges` `{name, week_start, participant_ids}` | Creates a weekly friend challenge; the creator takes part right away, the listed friends are invited | 201, 422 not a Monday, past week, or an invitee is not a friend |
| `GET /api/challenges/invitations` | Challenges the user is invited to and has not answered | 200 |
| `POST /api/challenges/{id}/invitation/accept` | Accepts an invitation; the user takes part from now on | 200, 404 no open invitation |
| `DELETE /api/challenges/{id}/invitation` | Declines an invitation | 204, 404 no open invitation |
| `GET /api/challenges` | Challenges the user takes part in | 200 |
| `GET /api/challenges/personal` | The user's personal weekly challenge (see below) | 200 |
| `GET /api/challenges/{id}` | One challenge with its participants and the invited friends who have not accepted yet | 200, 403 not a participant (admins may), 404 |
| `GET /api/challenges/{id}/leaderboard` | Workouts per participant in the challenge week, ranked; equal counts share a rank | 200, 403, 404 |
| `DELETE /api/challenges/{id}` | Deletes a challenge (creator or admin) | 204, 403, 404 |
| `GET /api/challenges/health` | Liveness and readiness probe, no token | 200 |

Input limits for workouts: `type` 1–50 characters, `duration_min` 1–600, `note` up to 500 characters,
`performed_at` not in the future; exercises from the fixed list `squat`, `bench_press`, `deadlift`,
`overhead_press`, `barbell_row`, `pull_up`, with 0–500 kg, 1–20 sets and 1–100 reps. Challenge names
1–100 characters, at most 20 invited participants.

### Personal weekly challenge

`GET /api/challenges/personal` returns one goal for each of the six exercises (example shortened to one goal):

```json
{
  "week_start": "2026-12-07",
  "goals": [
    {"exercise": "squat", "label": "Squat", "unit": "kg", "last_week_best": 1980.0,
     "target": 1584, "this_week_best": 1600.0, "done": true}
  ],
  "reached": 1,
  "total": 6
}
```

- Volume of one exercise entry = weight × sets × reps; for pull-ups sets × reps (unit `reps`), because
  body-weight pull-ups are logged with 0 kg.
- `target` = 80 % of last week's best single entry, rounded up. Without an entry last week a starter goal
  applies (`last_week_best` is `null`): squat and deadlift 960 kg, bench press and barbell row 720 kg,
  overhead press 480 kg, pull-ups 15 reps.
- A goal is `done` when one entry this week reaches the target; entries are not added up.

## Example

```bash
TOKEN=...   # access token from Keycloak
curl -s -X POST https://group-18-m7011e-ltu.se/api/workouts \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"type": "strength", "duration_min": 60,
       "exercises": [{"exercise": "squat", "weight_kg": 100, "sets": 3, "reps": 5}]}'
```
