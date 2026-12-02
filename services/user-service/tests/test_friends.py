import pytest


@pytest.fixture
def send_request(client, auth_header):
    def _send(token, username):
        return client.post("/api/users/me/friend-requests", json={"username": username}, headers=auth_header(token))

    return _send


@pytest.fixture
def befriend(client, auth_header, send_request):
    """Makes two registered users friends; returns the friendship request id."""

    def _befriend(token_a, username_b, token_b):
        request_id = send_request(token_a, username_b).get_json()["id"]
        response = client.post(f"/api/users/me/friend-requests/{request_id}/accept", headers=auth_header(token_b))
        assert response.status_code == 200
        return request_id

    return _befriend


def friendship_events(publisher):
    return [event for event in publisher.events if event[0].startswith("friendship.")]


def test_send_request_returns_201(register, send_request, publisher):
    _, alice = register("alice")
    register("bob")

    response = send_request(alice, "bob")

    assert response.status_code == 201
    body = response.get_json()
    assert body["requester"]["username"] == "alice"
    assert body["addressee"]["username"] == "bob"
    assert body["status"] == "pending"
    assert friendship_events(publisher) == []  # only an accepted request is an event


def test_request_without_own_profile_returns_404(register, make_token, send_request):
    register("bob")

    assert send_request(make_token(username="ghost"), "bob").status_code == 404


def test_request_to_unknown_username_returns_404(register, send_request):
    _, alice = register("alice")

    assert send_request(alice, "nobody").status_code == 404


def test_request_to_self_returns_422(register, send_request):
    _, alice = register("alice")

    assert send_request(alice, "alice").status_code == 422


def test_request_without_username_returns_422(client, register, auth_header):
    _, alice = register("alice")

    response = client.post("/api/users/me/friend-requests", json={}, headers=auth_header(alice))

    assert response.status_code == 422


def test_duplicate_request_returns_409(register, send_request):
    _, alice = register("alice")
    register("bob")
    send_request(alice, "bob")

    assert send_request(alice, "bob").status_code == 409


def test_reverse_request_while_pending_returns_409(register, send_request):
    _, alice = register("alice")
    _, bob = register("bob")
    send_request(alice, "bob")

    response = send_request(bob, "alice")

    assert response.status_code == 409


def test_list_requests_shows_incoming_and_outgoing(client, register, send_request, auth_header):
    _, alice = register("alice")
    _, bob = register("bob")
    send_request(alice, "bob")

    alice_view = client.get("/api/users/me/friend-requests", headers=auth_header(alice)).get_json()
    bob_view = client.get("/api/users/me/friend-requests", headers=auth_header(bob)).get_json()

    assert [r["addressee"]["username"] for r in alice_view["outgoing"]] == ["bob"]
    assert alice_view["incoming"] == []
    assert [r["requester"]["username"] for r in bob_view["incoming"]] == ["alice"]


def test_only_addressee_can_accept(client, register, send_request, auth_header):
    _, alice = register("alice")
    register("bob")
    request_id = send_request(alice, "bob").get_json()["id"]

    response = client.post(f"/api/users/me/friend-requests/{request_id}/accept", headers=auth_header(alice))

    assert response.status_code == 403


def test_accept_unknown_request_returns_404(client, register, auth_header):
    _, alice = register("alice")

    assert client.post("/api/users/me/friend-requests/999/accept", headers=auth_header(alice)).status_code == 404


def test_accept_publishes_friendship_created(register, befriend, publisher):
    alice_id, alice = register("alice")
    bob_id, bob = register("bob")

    befriend(alice, "bob", bob)

    user_a, user_b = sorted([alice_id, bob_id])
    assert friendship_events(publisher) == [("friendship.created", {"user_a": user_a, "user_b": user_b})]


def test_accept_twice_returns_409(client, register, befriend, auth_header):
    _, alice = register("alice")
    _, bob = register("bob")
    request_id = befriend(alice, "bob", bob)

    response = client.post(f"/api/users/me/friend-requests/{request_id}/accept", headers=auth_header(bob))

    assert response.status_code == 409


def test_friends_list_works_in_both_directions(client, register, befriend, auth_header):
    _, alice = register("alice")
    _, bob = register("bob")
    befriend(alice, "bob", bob)

    alice_friends = client.get("/api/users/me/friends", headers=auth_header(alice)).get_json()
    bob_friends = client.get("/api/users/me/friends", headers=auth_header(bob)).get_json()

    assert [f["username"] for f in alice_friends] == ["bob"]
    assert [f["username"] for f in bob_friends] == ["alice"]


def test_pending_request_is_not_a_friend(client, register, send_request, auth_header):
    _, alice = register("alice")
    register("bob")
    send_request(alice, "bob")

    assert client.get("/api/users/me/friends", headers=auth_header(alice)).get_json() == []


def test_addressee_can_decline_request(client, register, send_request, auth_header):
    _, alice = register("alice")
    _, bob = register("bob")
    request_id = send_request(alice, "bob").get_json()["id"]

    response = client.delete(f"/api/users/me/friend-requests/{request_id}", headers=auth_header(bob))

    assert response.status_code == 204
    assert client.get("/api/users/me/friend-requests", headers=auth_header(bob)).get_json()["incoming"] == []


def test_third_user_cannot_decline_request(client, register, send_request, auth_header):
    _, alice = register("alice")
    register("bob")
    _, carol = register("carol")
    request_id = send_request(alice, "bob").get_json()["id"]

    response = client.delete(f"/api/users/me/friend-requests/{request_id}", headers=auth_header(carol))

    assert response.status_code == 403


def test_remove_friend_publishes_removed(client, register, befriend, auth_header, publisher):
    alice_id, alice = register("alice")
    bob_id, bob = register("bob")
    befriend(alice, "bob", bob)

    response = client.delete(f"/api/users/me/friends/{bob_id}", headers=auth_header(alice))

    assert response.status_code == 204
    user_a, user_b = sorted([alice_id, bob_id])
    assert friendship_events(publisher)[-1] == ("friendship.removed", {"user_a": user_a, "user_b": user_b})
    assert client.get("/api/users/me/friends", headers=auth_header(bob)).get_json() == []


def test_remove_non_friend_returns_404(client, register, auth_header):
    _, alice = register("alice")
    bob_id, _ = register("bob")

    assert client.delete(f"/api/users/me/friends/{bob_id}", headers=auth_header(alice)).status_code == 404


def test_export_includes_friendship(client, register, send_request, auth_header):
    _, alice = register("alice")
    register("bob")
    send_request(alice, "bob")

    body = client.get("/api/users/me/export", headers=auth_header(alice)).get_json()

    assert [f["status"] for f in body["friendships"]] == ["pending"]


def test_search_finds_others_by_part_of_username(client, register, auth_header):
    _, alice = register("alice")
    register("alina")
    register("bob")

    response = client.get("/api/users/search?q=ali", headers=auth_header(alice))

    assert response.status_code == 200
    assert [u["username"] for u in response.get_json()] == ["alina"]


def test_search_treats_underscore_literally(client, register, auth_header):
    register("a_b")
    register("axb")
    _, searcher = register("searcher")

    response = client.get("/api/users/search?q=a_b", headers=auth_header(searcher))

    assert [u["username"] for u in response.get_json()] == ["a_b"]


def test_search_treats_percent_literally(client, register, auth_header):
    _, alice = register("alice")
    register("bob")

    response = client.get("/api/users/search?q=%25%25", headers=auth_header(alice))

    assert response.status_code == 200
    assert response.get_json() == []


def test_search_with_one_character_returns_422(client, register, auth_header):
    _, alice = register("alice")

    assert client.get("/api/users/search?q=a", headers=auth_header(alice)).status_code == 422


def test_search_without_token_returns_401(client):
    assert client.get("/api/users/search?q=alice").status_code == 401
