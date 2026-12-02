"""Test doubles for the two outside systems the user-service talks to (RabbitMQ and the Keycloak admin API)."""


class FakePublisher:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def publish(self, routing_key: str, payload: dict) -> None:
        self.events.append((routing_key, payload))


class FakeIdentityAdmin:
    def __init__(self):
        self.deleted: list[str] = []

    def delete_user(self, user_id: str) -> None:
        self.deleted.append(user_id)
