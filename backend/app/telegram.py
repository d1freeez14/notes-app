"""Thin, send-only Telegram Bot API client with bounded retries.

Kept deliberately small and dependency-light (httpx is already in requirements).
Network access and sleeping are injectable so the retry logic is unit-testable
without real network calls (see tests/test_telegram.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

from .config import settings

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 10.0
_BASE_BACKOFF_SECONDS = 0.5
_MAX_RETRY_AFTER_SECONDS = 60.0  # never let a server-supplied hint stall a worker for long


class TelegramError(RuntimeError):
    """Raised when a message could not be delivered (after exhausting retries)."""


def _retry_after_seconds(resp: httpx.Response) -> float | None:
    """Honour Telegram's throttling hint (JSON parameters.retry_after or header).

    Clamped to a sane [0, _MAX_RETRY_AFTER_SECONDS] range so a hostile or buggy
    value can't pin a worker thread.
    """
    raw: object | None = None
    try:
        raw = resp.json().get("parameters", {}).get("retry_after")
    except (ValueError, AttributeError):
        raw = None
    if raw is None:
        raw = resp.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(value, _MAX_RETRY_AFTER_SECONDS))


def send_message(
    chat_id: str | int,
    text: str,
    *,
    token: str | None = None,
    api_base: str | None = None,
    max_retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
    client_factory: Callable[[], httpx.Client] | None = None,
) -> None:
    """Send a Telegram message, retrying transient failures (429 / 5xx / network).

    Raises TelegramError if no token is configured, on a permanent 4xx
    (e.g. a bad chat id), or once retries are exhausted.
    """
    token = token or settings.telegram_bot_token
    if not token:
        raise TelegramError("Telegram bot token is not configured")

    base = (api_base or settings.telegram_api_base).rstrip("/")
    url = f"{base}/bot{token}/sendMessage"
    payload = {"chat_id": str(chat_id), "text": text}
    factory = client_factory or (lambda: httpx.Client(timeout=_DEFAULT_TIMEOUT))

    last_error = "unknown error"
    for attempt in range(max_retries + 1):
        wait: float
        try:
            with factory() as client:
                resp = client.post(url, json=payload)
        except httpx.HTTPError as exc:
            last_error = f"request error: {exc}"
            wait = _BASE_BACKOFF_SECONDS * (2**attempt)
        else:
            if resp.status_code < 300:
                return
            last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = _retry_after_seconds(resp)
                wait = (
                    retry_after if retry_after is not None else _BASE_BACKOFF_SECONDS * (2**attempt)
                )
            else:
                # Permanent client error (bad chat id, bot blocked, ...). Don't retry.
                raise TelegramError(f"Telegram rejected the message: {last_error}")

        if attempt == max_retries:
            break
        logger.warning("Telegram send retry %d/%d: %s", attempt + 1, max_retries, last_error)
        sleep(wait)

    raise TelegramError(f"Telegram send failed after {max_retries + 1} attempt(s): {last_error}")
