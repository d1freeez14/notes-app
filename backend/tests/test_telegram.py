import json

import httpx
import pytest

from app.telegram import TelegramError, send_message

API_BASE = "http://telegram.test"


def _factory(handler):
    return lambda: httpx.Client(transport=httpx.MockTransport(handler))


def _send(handler, **kwargs):
    sleeps: list[float] = []
    send_message(
        kwargs.pop("chat_id", "123"),
        kwargs.pop("text", "hi"),
        token=kwargs.pop("token", "tok"),
        api_base=API_BASE,
        sleep=sleeps.append,
        client_factory=_factory(handler),
        **kwargs,
    )
    return sleeps


def test_send_success():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True})

    _send(handler)
    assert seen["url"] == f"{API_BASE}/bottok/sendMessage"
    assert seen["body"] == {"chat_id": "123", "text": "hi"}


def test_missing_token_raises():
    with pytest.raises(TelegramError):
        send_message("1", "x", token=None, api_base=API_BASE)


def test_empty_token_from_settings_raises(monkeypatch):
    # Mirrors the Docker default where TELEGRAM_BOT_TOKEN is an empty string.
    from app import config

    monkeypatch.setattr(config.settings, "telegram_bot_token", "")
    with pytest.raises(TelegramError):
        send_message("1", "x", api_base=API_BASE)


def test_retries_429_then_succeeds():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"parameters": {"retry_after": 0}})
        return httpx.Response(200, json={"ok": True})

    sleeps = _send(handler, max_retries=2)
    assert calls["n"] == 2
    assert sleeps == [0.0]  # honoured retry_after


def test_retries_exhausted_on_5xx():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, text="busy")

    with pytest.raises(TelegramError):
        _send(handler, max_retries=1)
    assert calls["n"] == 2  # initial + 1 retry


def test_permanent_4xx_not_retried():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(400, json={"description": "chat not found"})

    with pytest.raises(TelegramError):
        _send(handler, max_retries=3)
    assert calls["n"] == 1  # no retry on a permanent client error


def test_network_error_then_success():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, json={"ok": True})

    sleeps = _send(handler, max_retries=2)
    assert calls["n"] == 2
    assert len(sleeps) == 1  # backed off once before retrying
