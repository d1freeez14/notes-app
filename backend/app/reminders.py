"""Date-based Telegram reminders: find due notes and deliver them once.

Semantics: a note is *due* when its ``note_date`` has arrived in UTC
(``note_date <= today``) and the owner has linked Telegram and enabled
notifications. Using ``<=`` (rather than ``==``) means reminders still go out
after downtime instead of being silently skipped.

Idempotency: each note is *claimed* (``reminder_sent_at`` set) with a
conditional UPDATE before the message is sent, so a reminder is never delivered
twice — even if several scheduler processes run concurrently. If the send
fails, the claim is released so the next tick retries.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import Note, User
from .telegram import TelegramError, send_message

logger = logging.getLogger(__name__)


def due_notes(db: Session, today: date) -> list[Note]:
    """Notes whose reminder should fire on or before ``today`` and hasn't yet."""
    return (
        db.query(Note)
        .join(User, Note.user_id == User.id)
        .filter(
            User.notifications_enabled.is_(True),
            User.telegram_chat_id.is_not(None),
            Note.archived_at.is_(None),
            Note.note_date.is_not(None),
            Note.note_date <= today,
            Note.reminder_sent_at.is_(None),
        )
        .order_by(Note.note_date.asc(), Note.id.asc())
        .all()
    )


def _reminder_text(title: str, note_date: date) -> str:
    return f'🔔 Reminder: "{title}" is due on {note_date.isoformat()}.'


def deliver_due_reminders(db: Session, *, now: datetime | None = None, send=None) -> int:
    """Deliver all due reminders. Returns the number actually sent.

    ``send`` defaults to :func:`app.telegram.send_message`; it is resolved at
    call time (not bound as a default) so it stays monkeypatch-friendly.
    """
    now = now or datetime.now(UTC)
    if send is None:
        send = send_message
    # Snapshot everything we need up front: the per-note commits below expire ORM
    # state, so reading note.owner/title afterwards would trigger reloads.
    due = [
        (note.id, note.owner.telegram_chat_id, _reminder_text(note.title, note.note_date))
        for note in due_notes(db, now.date())
    ]
    delivered = 0
    for note_id, chat_id, text in due:
        # Claim atomically: only one process can flip NULL -> now.
        claimed = (
            db.query(Note)
            .filter(Note.id == note_id, Note.reminder_sent_at.is_(None))
            .update({Note.reminder_sent_at: now}, synchronize_session=False)
        )
        db.commit()
        if not claimed:
            continue

        try:
            send(chat_id, text)
        except TelegramError as exc:
            # Release the claim so a later tick can retry this note.
            db.query(Note).filter(Note.id == note_id).update(
                {Note.reminder_sent_at: None}, synchronize_session=False
            )
            db.commit()
            logger.warning("Reminder for note %s failed, will retry: %s", note_id, exc)
            continue

        delivered += 1
        logger.info("Sent reminder for note %s to chat %s", note_id, chat_id)
    return delivered


def run_reminder_tick() -> int:
    """One scheduler iteration: open a session and deliver due reminders."""
    db = SessionLocal()
    try:
        return deliver_due_reminders(db)
    finally:
        db.close()
