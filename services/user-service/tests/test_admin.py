import pytest


@pytest.fixture
def admin_token(make_token):
    return make_token(username="admin", roles=("user", "admin"))


def test_admin_lists_users(client, register, auth_header, admin_token):
    register("alice")
    register("bob")

    response = client.get("/api/users/", headers=auth_header(admin_token))

    assert response.status_code == 200
    assert sorted(u["username"] for u in response.get_json()) == ["alice", "bob"]


def test_normal_user_cannot_list_users(client, register, auth_header):
    _, token = register("alice")

    assert client.get("/api/users/", headers=auth_header(token)).status_code == 403


def test_admin_deletes_user(client, register, auth_header, admin_token, publisher, identity):
    user_id, _ = register("alice")

    response = client.delete(f"/api/users/{user_id}", headers=auth_header(admin_token))

    assert response.status_code == 204
    assert identity.deleted == [user_id]
    assert publisher.events[-1] == ("user.deleted", {"user_id": user_id})
    assert client.get("/api/users/", headers=auth_header(admin_token)).get_json() == []


def test_admin_delete_unknown_user_returns_404(client, auth_header, admin_token, identity):
    response = client.delete("/api/users/6f1c2b9a-0000-4c3d-8e9f-0a1b2c3d4e5f", headers=auth_header(admin_token))

    assert response.status_code == 404
    assert identity.deleted == []


def test_normal_user_cannot_delete_others(client, register, auth_header):
    victim_id, _ = register("alice")
    _, token = register("bob")

    assert client.delete(f"/api/users/{victim_id}", headers=auth_header(token)).status_code == 403
