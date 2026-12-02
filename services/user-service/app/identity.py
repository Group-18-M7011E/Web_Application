"""Deletes accounts in Keycloak via its admin REST API (needed for full account deletion, GDPR)."""
import requests

TIMEOUT_SECONDS = 5


class KeycloakAdmin:
    def __init__(self, base_url: str, realm: str, client_id: str, client_secret: str):
        self._base_url = base_url
        self._realm = realm
        self._client_id = client_id
        self._client_secret = client_secret

    def _access_token(self) -> str:
        # Client credentials grant: the user-service logs in as its own service account,
        # which only has the realm-management roles manage-users and view-users.
        response = requests.post(
            f"{self._base_url}/realms/{self._realm}/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()["access_token"]

    def delete_user(self, user_id: str) -> None:
        response = requests.delete(
            f"{self._base_url}/admin/realms/{self._realm}/users/{user_id}",
            headers={"Authorization": f"Bearer {self._access_token()}"},
            timeout=TIMEOUT_SECONDS,
        )
        if response.status_code == 404:
            return  # already gone: deleting twice is fine
        response.raise_for_status()
