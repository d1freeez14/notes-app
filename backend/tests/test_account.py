def _register_login(client, username="user1", password="pw123456"):
    client.post("/api/auth/register", json={"username": username, "password": password})
    r = client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_change_password(client):
    h = _register_login(client)

    # Wrong old password.
    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "wrong", "new_password": "newpass123"},
    )
    assert r.status_code == 401

    # Correct old password.
    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "pw123456", "new_password": "newpass123"},
    )
    assert r.status_code == 200

    # Old password no longer works.
    r = client.post("/api/auth/login", data={"username": "user1", "password": "pw123456"})
    assert r.status_code == 401

    # New password works.
    r = client.post("/api/auth/login", data={"username": "user1", "password": "newpass123"})
    assert r.status_code == 200


def test_change_password_wrong_current_password_is_rate_limited(client):
    h = _register_login(client)

    for _ in range(5):
        r = client.post(
            "/api/account/change-password",
            headers=h,
            json={"current_password": "wrong", "new_password": "newpass123"},
        )
        assert r.status_code == 401

    r = client.post(
        "/api/account/change-password",
        headers=h,
        json={"current_password": "wrong", "new_password": "newpass123"},
    )
    assert r.status_code == 429


def test_delete_account(client):
    h = _register_login(client, "alice", "pw123456")
    client.post("/api/notes", headers=h, json={"title": "mine", "content": ""})

    # Wrong password.
    r = client.request(
        "DELETE",
        "/api/account",
        headers=h,
        json={"password": "wrong"},
    )
    assert r.status_code == 401

    # Correct password.
    r = client.request(
        "DELETE",
        "/api/account",
        headers=h,
        json={"password": "pw123456"},
    )
    assert r.status_code == 204

    # Subsequent requests with the old token should fail (user gone).
    r = client.get("/api/notes", headers=h)
    assert r.status_code == 401

    # Username can now be taken by a new registration.
    r = client.post("/api/auth/register", json={"username": "alice", "password": "newpass123"})
    assert r.status_code == 201


def test_account_me_defaults(client):
    h = _register_login(client)
    r = client.get("/api/account/me", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "user1"
    assert body["telegram_chat_id"] is None
    assert body["notifications_enabled"] is False


def test_link_and_unlink_telegram(client):
    h = _register_login(client)

    r = client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": " 123456 "})
    assert r.status_code == 200
    assert r.json()["telegram_chat_id"] == "123456"  # trimmed

    assert client.get("/api/account/me", headers=h).json()["telegram_chat_id"] == "123456"

    r = client.request("DELETE", "/api/account/telegram", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["telegram_chat_id"] is None
    assert body["notifications_enabled"] is False


def test_link_telegram_rejects_blank(client):
    h = _register_login(client)
    r = client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "   "})
    assert r.status_code == 422


def test_enable_notifications_requires_linked_telegram(client):
    h = _register_login(client)

    # Cannot enable without a linked chat.
    r = client.put("/api/account/notifications", headers=h, json={"enabled": True})
    assert r.status_code == 400

    client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "555"})
    r = client.put("/api/account/notifications", headers=h, json={"enabled": True})
    assert r.status_code == 200
    assert r.json()["notifications_enabled"] is True

    # Unlinking turns notifications back off.
    client.request("DELETE", "/api/account/telegram", headers=h)
    assert client.get("/api/account/me", headers=h).json()["notifications_enabled"] is False


def test_send_test_message_guards(client):
    h = _register_login(client)

    # Not linked yet.
    r = client.post("/api/account/telegram/test", headers=h)
    assert r.status_code == 400

    # Linked but no bot token configured on the server.
    client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "777"})
    r = client.post("/api/account/telegram/test", headers=h)
    assert r.status_code == 503


def test_send_test_message_success(client, monkeypatch):
    from app import config
    from app.routers import account as account_router

    h = _register_login(client)
    client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "777"})
    monkeypatch.setattr(config.settings, "telegram_bot_token", "test-token")

    captured = {}

    def fake_send(chat_id, text):
        captured["chat_id"] = chat_id
        captured["text"] = text

    monkeypatch.setattr(account_router, "send_message", fake_send)
    r = client.post("/api/account/telegram/test", headers=h)
    assert r.status_code == 200
    assert captured["chat_id"] == "777"


def test_send_test_message_propagates_failure(client, monkeypatch):
    from app import config
    from app.routers import account as account_router
    from app.telegram import TelegramError

    h = _register_login(client)
    client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "777"})
    monkeypatch.setattr(config.settings, "telegram_bot_token", "test-token")

    def boom(chat_id, text):
        raise TelegramError("bad chat")

    monkeypatch.setattr(account_router, "send_message", boom)
    r = client.post("/api/account/telegram/test", headers=h)
    assert r.status_code == 502


def test_send_test_message_is_rate_limited(client, monkeypatch):
    from app import config
    from app.routers import account as account_router

    h = _register_login(client)
    client.put("/api/account/telegram", headers=h, json={"telegram_chat_id": "777"})
    monkeypatch.setattr(config.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(account_router, "send_message", lambda chat_id, text: None)

    for _ in range(5):
        assert client.post("/api/account/telegram/test", headers=h).status_code == 200
    assert client.post("/api/account/telegram/test", headers=h).status_code == 429
