# Performance analysis (REQ17, REQ18)

**Result:** Outlift served 173 requests/s from 400 simulated users with a median response time of 88 ms.
Up to 200 users everything scaled linearly. The bottleneck is the **challenge-service**: one pod with two
gunicorn sync workers. At 400 users its tail latency tripled while the database and the node still had headroom.
A second replica now runs; a re-run could not show its effect because the test data had grown, which points at
the next suspected bottleneck: query cost and response size of the workout data (documented, not worked on).

Measured on 4 Dec 2026 against the live system (https://group-18-m7011e-ltu.se).

## Method

- **Tool:** [Locust](https://locust.io), script [loadtest/locustfile.py](../loadtest/locustfile.py) (REQ18). Test users from [loadtest/create_users.py](../loadtest/create_users.py): 50 accounts, in friend pairs, each pair sharing a challenge for the current week.
- **What a virtual user does:** Keycloak login (password grant) at start, then with 1–3 s think time: poll its challenge leaderboard (weight 5, what the frontend does every 10 s), list its workouts of the week (3), list friends (2), log a workout (1). Above 50 users, accounts are shared.
- **Load levels:** 10, 50, 100, 200 users (one Locust process) and 400 users (`--processes 4`, so the client is not the limit), 3 minutes each, spawn rate 10/s (400: 20/s).
- **Cluster resources:** `kubectl top pods` every 15 s during all runs ([raw log](performance-data/cluster-top.txt)); averages below over the last 2.5 minutes of each run.
- **System under test:** single K3s VM, 4 vCPU, 7.7 GiB RAM. One replica of every component; user-service and challenge-service each run gunicorn with 2 sync workers.
- **Client:** a MacBook on the LTU network in Luleå. The ~60 ms minimum response time is mostly network round trip and TLS.

Raw Locust results: [performance-data/](performance-data/) (`u<users>_stats.csv`, `u<users>_failures.csv`).

## Results

| Users | Requests/s | Median | p95 | p99 | Failures |
| --- | --- | --- | --- | --- | --- |
| 10 | 5.0 | 76 ms | 110 ms | 460 ms | 0 |
| 50 | 24.4 | 76 ms | 98 ms | 430 ms | 0 |
| 100 | 47.9 | 75 ms | 100 ms | 430 ms | 0 |
| 200 | 92.5 | 77 ms | 130 ms | 750 ms | 1 (0.01 %) |
| 400 | 173.0 | 88 ms | 320 ms | 880 ms | 51 (0.16 %) |

p95 per endpoint, by service:

| Endpoint | Service | 100 users | 200 users | 400 users |
| --- | --- | --- | --- | --- |
| `GET /api/challenges/{id}/leaderboard` | challenge-service | 93 ms | 120 ms | 290 ms |
| `GET /api/workouts?week=` | challenge-service | 88 ms | 120 ms | 300 ms |
| `POST /api/workouts` | challenge-service | 200 ms | 210 ms | 340 ms |
| `GET /api/users/me/friends` | user-service | 82 ms | 84 ms | 92 ms |
| Keycloak login | keycloak | 810 ms | 730 ms | 8074 ms (timeouts) |

Average CPU (cores) during each run:

| Users | challenge-service | user-service | PostgreSQL | RabbitMQ | Keycloak | Node total (of 4) |
| --- | --- | --- | --- | --- | --- | --- |
| idle | 0.00 | 0.00 | 0.03 | 0.17 | 0.01 | 0.53 |
| 10 | 0.04 | 0.01 | 0.03 | 0.17 | 0.01 | 0.63 |
| 50 | 0.20 | 0.04 | 0.08 | 0.15 | 0.01 | 0.90 |
| 100 | 0.35 | 0.07 | 0.12 | 0.17 | 0.06 | 1.29 |
| 200 | 0.59 | 0.12 | 0.18 | 0.15 | 0.08 | 1.76 |
| 400 | 0.91 | 0.18 | 0.25 | 0.15 | 0.12 | 2.16 |

Memory stayed flat in all runs (challenge-service 120 MiB, user-service 130 MiB, PostgreSQL < 100 MiB).

## Bottleneck: the challenge-service

1. **It carries most of the traffic.** Leaderboard polling and the workout endpoints are about 81 % of all requests (140 of 173 requests/s at 400 users).
2. **Its latency rises first.** From 200 to 400 users its p95 more than doubles (120 → 290–340 ms), while the user-service endpoint stays at 92 ms on the same node.
3. **It runs out of worker slots, not CPU.** The pod has 2 gunicorn sync workers, so it handles 2 requests at a time; a worker also stays blocked while it waits for PostgreSQL. Its CPU grew linearly up to 200 users (about 8 millicores per request/s), but at 400 users it reached 0.91 cores instead of the ≈ 1.2 cores linear growth predicts, and throughput was 173 instead of ≈ 185 requests/s: requests queue in front of the two workers.
4. **The rest has headroom.** PostgreSQL used 0.25 cores, the whole node 54 % of its CPU, memory was flat.

### Ways to remove it

- **Scale out (done):** `challengeService.replicas: 2` (or a HorizontalPodAutoscaler on CPU). The service is stateless, so replicas share the load behind its Kubernetes Service. Its effect could not be measured cleanly, see the re-run below.
- **More concurrency per pod:** gunicorn `--workers 4` or `--threads 4` (gthread), so a request waiting for the database does not block a whole worker.
- **Cheaper leaderboard polls:** cache the leaderboard per challenge for a few seconds, or add a composite index on `workouts(user_id, performed_at)` that matches the leaderboard query.

## Re-run with two challenge-service replicas

After the change we repeated the 400-user run (same script and settings, [raw data](performance-data/u400-after_stats.csv), [cluster log](performance-data/cluster-top-after.txt)).

| 400 users | 1 replica | 2 replicas |
| --- | --- | --- |
| Requests/s | 173.0 | 173.5 |
| Median / p95 / p99 | 88 / 320 / 880 ms | 110 / 730 / 2000 ms |
| p95 `GET /api/users/me/friends` (user-service) | 92 ms | 100 ms |
| p95 leaderboard / workout list (challenge-service) | 290 / 300 ms | 700 / 730 ms |
| Average response size of `GET /api/workouts?week=` | 13.3 KB | 21.7 KB |
| Failures | 51 (Keycloak logins) | 0 |
| CPU challenge-service (all pods) | 0.91 cores | 1.06 cores (2 × ~0.53) |
| CPU PostgreSQL / node total | 0.25 / 2.16 cores | 0.26 / 2.27 cores |

**The two runs are not comparable, because the test data grew between them.** Every run logged workouts for the same 50 test accounts (about 2,700 in a 400-user run), and the data was not reset in between. Before the re-run each account had roughly twice as many workouts in the current week as before the first 400-user run: the weekly workout list grew from 13.3 to 21.7 KB per response, and the leaderboard counts more rows. Exactly these challenge-service endpoints got slower, while the user-service endpoint, whose data did not grow, stayed at about the same latency (92 → 100 ms). A test user logs over 100 workouts per week, far more than a real user (a few per week).

What the re-run does show:

- **Load balancing works:** both challenge-service pods used the same CPU (about 0.53 cores each).
- **Logins waited instead of failing:** no connection timeouts this time; Keycloak logins took longer instead (median 2.6 s, p95 7.7 s). We could not collect Keycloak and Traefik logs during this run, so the reason for the difference to the first run is unknown.

### New suspected bottleneck: growing data in the challenge-service queries (not worked on)

With more workouts per user, the challenge-service endpoints that read workouts (`GET /api/workouts?week=` returns the whole week, the leaderboard counts every workout of every participant in the week) and the workout inserts got slower. This points at query cost and response size growing with the data, so the database side rather than the number of pods. We document this and do not change it in this project. Next steps would be:

- reset the test data before every run (`create_users.py --delete`, then create again) and give the load test a realistic write rate, so runs are comparable;
- a composite index on `workouts(user_id, performed_at)` for both queries;
- paginate `GET /api/workouts` instead of returning the whole week;
- then repeat the 1-replica / 2-replica comparison on identical data.

## Other observations

- **Login bursts:** all 51 failures at 400 users were Keycloak logins that hit a connection timeout within 10 s of ramp-up, when 20 users per second logged in and Keycloak used up to 1.1 cores (password hashing is expensive by design). After ramp-up there were no failures. From the data we cannot tell whether the connections failed at Keycloak, at Traefik or on the client; a second Keycloak replica or a slower ramp-up would show it. In normal use a user logs in once per session.
- **The single failure at 200 users** was a DNS lookup error on the client (`nodename nor servname provided`), not a server error.
- **RabbitMQ** uses about 0.15 cores even when idle: the Erlang VM busy-waits for work. It does not grow with load.
- **Writes** (`POST /api/workouts`) are slower than reads (p95 200 ms at 100 users) because every write waits for the PostgreSQL commit.

## Reproduce

See [loadtest/README.md](../loadtest/README.md). Afterwards remove the test users with `python create_users.py --count 50 --delete`.
