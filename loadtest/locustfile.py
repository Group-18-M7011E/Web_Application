"""Locust load test for Outlift (REQ18): simulates logged-in users doing what users do most.

Each virtual user logs in as one of the test users from create_users.py (password grant against
Keycloak, client outlift-loadtest), then repeatedly: polls the leaderboard of its challenge (what the
frontend does every 10 s), lists its workouts of the week, looks at its friends, and sometimes logs a workout.

  locust -f locustfile.py --host https://group-18-m7011e-ltu.se --headless -u 50 -r 5 -t 3m --csv results/u50
"""
import datetime as dt
import itertools
import os
import time

from locust import HttpUser, between, task

USER_COUNT = int(os.environ.get("LOADTEST_USERS", "50"))
PASSWORD = os.environ.get("LOADTEST_PASSWORD", "loadtest-pass")
TOKEN_REFRESH_SECONDS = 240  # Keycloak access tokens are valid for 5 minutes

_next_user = itertools.count()


def this_monday() -> str:
    today = dt.datetime.now(dt.timezone.utc).date()
    return (today - dt.timedelta(days=today.weekday())).isoformat()


class OutliftUser(HttpUser):
    wait_time = between(1, 3)  # think time between two actions of one user

    def on_start(self):
        # Virtual users take the test accounts in turn; with more virtual users than accounts, accounts are shared.
        self.username = f"loadtest-{next(_next_user) % USER_COUNT + 1:03d}"
        self.login()
        response = self.client.get("/api/challenges", headers=self.headers, name="/api/challenges")
        challenges = response.json() if response.ok else []
        self.challenge_id = challenges[0]["id"] if challenges else None

    def login(self):
        response = self.client.post(
            "/auth/realms/outlift/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "outlift-loadtest",
                "username": self.username,
                "password": PASSWORD,
            },
            name="keycloak: login",
        )
        response.raise_for_status()
        self.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        self.logged_in_at = time.monotonic()

    def refresh_if_needed(self):
        if time.monotonic() - self.logged_in_at > TOKEN_REFRESH_SECONDS:
            self.login()

    @task(5)
    def poll_leaderboard(self):
        self.refresh_if_needed()
        if self.challenge_id is not None:
            self.client.get(
                f"/api/challenges/{self.challenge_id}/leaderboard",
                headers=self.headers,
                name="/api/challenges/[id]/leaderboard",
            )

    @task(3)
    def list_workouts(self):
        self.refresh_if_needed()
        self.client.get(f"/api/workouts?week={this_monday()}", headers=self.headers, name="/api/workouts?week")

    @task(2)
    def list_friends(self):
        self.refresh_if_needed()
        self.client.get("/api/users/me/friends", headers=self.headers, name="/api/users/me/friends")

    @task(1)
    def log_workout(self):
        self.refresh_if_needed()
        self.client.post(
            "/api/workouts", json={"type": "strength", "duration_min": 30}, headers=self.headers, name="POST /api/workouts"
        )
