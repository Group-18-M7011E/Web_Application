def test_put_me_creates_profile_and_publishes(client, make_token, auth_header, publisher):
    user_id = "6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f"
    token = make_token(sub=user_id, username="alice", name="Alice A")

    response = client.put("/api/users/me", headers=auth_header(token))

    assert response.status_code == 201
    body = response.get_json()
    assert body["id"] == user_id
    assert body["username"] == "alice"
    assert body["display_name"] == "Alice A"
    assert publisher.events == [("user.upserted", {"user_id": user_id, "display_name": "Alice A"})]


def test_put_me_twice_updates_and_returns_200(client, make_token, auth_header, publisher):
    user_id = "6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f"
    client.put("/api/users/me", headers=auth_header(make_token(sub=user_id, name="Alice")))

    response = client.put("/api/users/me", headers=auth_header(make_token(sub=user_id, name="Alice B")))

    assert response.status_code == 200
    assert response.get_json()["display_name"] == "Alice B"
    assert publisher.events[-1] == ("user.upserted", {"user_id": user_id, "display_name": "Alice B"})


def test_get_me_before_put_returns_404(client, make_token, auth_header):
    response = client.get("/api/users/me", headers=auth_header(make_token()))

    assert response.status_code == 404


def test_get_me_after_put_returns_profile(client, register, auth_header):
    user_id, token = register("alice")

    response = client.get("/api/users/me", headers=auth_header(token))

    assert response.status_code == 200
    assert response.get_json()["id"] == user_id


def test_get_me_without_token_returns_401(client):
    assert client.get("/api/users/me").status_code == 401


def test_export_contains_profile(client, register, auth_header):
    user_id, token = register("alice")

    response = client.get("/api/users/me/export", headers=auth_header(token))

    assert response.status_code == 200
    body = response.get_json()
    assert body["profile"]["id"] == user_id
    assert body["friendships"] == []


def test_export_before_put_returns_404(client, make_token, auth_header):
    assert client.get("/api/users/me/export", headers=auth_header(make_token())).status_code == 404


def test_delete_me_removes_data_keycloak_account_and_publishes(client, register, auth_header, publisher, identity):
    user_id, token = register("alice")

    response = client.delete("/api/users/me", headers=auth_header(token))

    assert response.status_code == 204
    assert identity.deleted == [user_id]
    assert publisher.events[-1] == ("user.deleted", {"user_id": user_id})
    assert client.get("/api/users/me", headers=auth_header(token)).status_code == 404


def test_delete_me_without_profile_still_deletes_keycloak_account(client, make_token, auth_header, identity):
    user_id = "6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f"

    response = client.delete("/api/users/me", headers=auth_header(make_token(sub=user_id)))

    assert response.status_code == 204
    assert identity.deleted == [user_id]


def test_concurrent_first_put_me_returns_200_not_500(client, make_token, auth_header, monkeypatch):
    """Two first logins at the same moment (e.g. two tabs): both requests see "no profile yet" and both insert.

    The second insert hits the primary key; it must then update the existing profile instead of failing.
    """
    from app.routes import profile

    user_id = "6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f"
    token = make_token(sub=user_id, name="Alice")
    assert client.put("/api/users/me", headers=auth_header(token)).status_code == 201

    real_find_user = profile._find_user
    calls = []

    def stale_on_first_call(uid):
        # Simulates the other request: the row exists, but this request did not see it yet.
        calls.append(uid)
        return None if len(calls) == 1 else real_find_user(uid)

    monkeypatch.setattr(profile, "_find_user", stale_on_first_call)

    response = client.put("/api/users/me", headers=auth_header(make_token(sub=user_id, name="Alice B")))

    assert response.status_code == 200
    assert response.get_json()["display_name"] == "Alice B"


def test_put_me_with_username_of_other_account_returns_409(client, register, make_token, auth_header):
    register("alice")
    other_account = make_token(sub="6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f", username="alice")

    response = client.put("/api/users/me", headers=auth_header(other_account))

    assert response.status_code == 409
