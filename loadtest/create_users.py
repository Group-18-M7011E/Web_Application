"""Creates (or deletes) the test users for the load test on a running Outlift system.

Creates loadtest-001 ... loadtest-NNN in Keycloak, logs each one in once (PUT /api/users/me creates the
profile), makes pairs of them friends (001+002, 003+004, ...) and lets the first of each pair create a
challenge for the current week and the second accepts the invitation. That way every virtual user has a
leaderboard to poll.

  KEYCLOAK_ADMIN_PASSWORD=... python create_users.py --count 50            # create
  KEYCLOAK_ADMIN_PASSWORD=... python create_users.py --count 50 --delete   # remove everything again

--delete uses DELETE /api/users/me, so profile, friendships, workouts, challenges and the Keycloak account go.
"""
import argparse
import datetime as dt
import os
import sys
import time

import requests

REALM = "outlift"
LOADTEST_CLIENT = "outlift-loadtest"
TIMEOUT = 15


def username(n: int) -> str:
    return f"loadtest-{n:03d}"


def admin_token(base: str) -> str:
    response = requests.post(
        f"{base}/auth/realms/master/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "admin-cli",
            "username": "admin",
            "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def user_token(base: str, name: str, password: str) -> str | None:
    response = requests.post(
        f"{base}/auth/realms/{REALM}/protocol/openid-connect/token",
        data={"grant_type": "password", "client_id": LOADTEST_CLIENT, "username": name, "password": password},
        timeout=TIMEOUT,
    )
    return response.json()["access_token"] if response.ok else None


def create_keycloak_user(base: str, admin: str, name: str, password: str) -> int:
    response = requests.post(
        f"{base}/auth/admin/realms/{REALM}/users",
        headers={"Authorization": f"Bearer {admin}"},
        json={
            "username": name,
            "enabled": True,
            "firstName": "Load",
            "lastName": name.split("-")[1],
            "email": f"{name}@example.com",
            "emailVerified": True,
            "credentials": [{"type": "password", "value": password, "temporary": False}],
        },
        timeout=TIMEOUT,
    )
    return response.status_code  # 201 created, 409 exists already


def this_monday() -> str:
    today = dt.datetime.now(dt.timezone.utc).date()
    return (today - dt.timedelta(days=today.weekday())).isoformat()


def create(base: str, count: int, password: str) -> None:
    admin = admin_token(base)
    tokens, ids = {}, {}
    for n in range(1, count + 1):
        name = username(n)
        status = create_keycloak_user(base, admin, name, password)
        tokens[n] = user_token(base, name, password)
        profile = requests.put(f"{base}/api/users/me", headers=auth(tokens[n]), timeout=TIMEOUT)
        profile.raise_for_status()
        ids[n] = profile.json()["id"]
        print(f"{name}: keycloak {status}, profile {profile.status_code}")

    for a in range(1, count, 2):
        b = a + 1
        requests.post(
            f"{base}/api/users/me/friend-requests", json={"username": username(b)}, headers=auth(tokens[a]), timeout=TIMEOUT
        )
        incoming = requests.get(f"{base}/api/users/me/friend-requests", headers=auth(tokens[b]), timeout=TIMEOUT).json()
        for request in incoming["incoming"]:
            requests.post(
                f"{base}/api/users/me/friend-requests/{request['id']}/accept", headers=auth(tokens[b]), timeout=TIMEOUT
            )

    time.sleep(3)  # the friendship.created events need a moment to reach the challenge-service
    for a in range(1, count, 2):
        response = requests.post(
            f"{base}/api/challenges",
            json={"name": f"load test {a}", "week_start": this_monday(), "participant_ids": [ids[a + 1]]},
            headers=auth(tokens[a]),
            timeout=TIMEOUT,
        )
        print(f"challenge {username(a)} + {username(a + 1)}: {response.status_code}")
        if response.ok:
            # Invited friends take part only after accepting the invitation.
            accepted = requests.post(
                f"{base}/api/challenges/{response.json()['id']}/invitation/accept",
                headers=auth(tokens[a + 1]),
                timeout=TIMEOUT,
            )
            print(f"  {username(a + 1)} accepts: {accepted.status_code}")


def delete(base: str, count: int, password: str) -> None:
    for n in range(1, count + 1):
        token = user_token(base, username(n), password)
        if token is None:
            print(f"{username(n)}: not found")
            continue
        response = requests.delete(f"{base}/api/users/me", headers=auth(token), timeout=TIMEOUT)
        print(f"{username(n)}: deleted ({response.status_code})")


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="https://group-18-m7011e-ltu.se")
    parser.add_argument("--count", type=int, default=50, help="number of test users (even number)")
    parser.add_argument("--password", default=os.environ.get("LOADTEST_PASSWORD", "loadtest-pass"))
    parser.add_argument("--delete", action="store_true", help="delete the test users instead of creating them")
    args = parser.parse_args()
    if "KEYCLOAK_ADMIN_PASSWORD" not in os.environ and not args.delete:
        sys.exit("Set KEYCLOAK_ADMIN_PASSWORD (see README: read it from the outlift-secrets Secret).")
    (delete if args.delete else create)(args.base_url.rstrip("/"), args.count, args.password)


if __name__ == "__main__":
    main()
