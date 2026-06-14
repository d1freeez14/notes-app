from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import reminders
from app.db import Base
from app.models import Note, User
from app.reminders import _reminder_text, deliver_due_reminders, due_notes, run_reminder_tick
from app.telegram import TelegramError

NOW = datetime(2026, 6, 12, 9, 0, tzinfo=UTC)
TODAY = NOW.date()


@pytest.fixture()
def make_session(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'reminders.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    yield engine, Session
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db(make_session):
    _engine, Session = make_session
    session = Session()
    try:
        yield session
    finally:
        session.close()


def _user(db, username="u", *, chat="123", enabled=True):
    user = User(
        username=username,
        password_hash="x",
        telegram_chat_id=chat,
        notifications_enabled=enabled,
    )
    db.add(user)
    db.flush()
    return user


def _note(db, user, *, note_date=TODAY, archived=False, sent=None):
    note = Note(user_id=user.id, title="T", content="", tags=[], note_date=note_date)
    if archived:
        note.archived_at = NOW
    if sent:
        note.reminder_sent_at = sent
    db.add(note)
    db.flush()
    return note


class _Recorder:
    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, chat_id, text):
        self.calls.append((chat_id, text))
        if self.fail:
            raise TelegramError("send failed")


def test_due_notes_filters(db):
    user = _user(db)
    due_today = _note(db, user, note_date=TODAY)
    overdue = _note(db, user, note_date=TODAY - timedelta(days=3))
    _note(db, user, note_date=TODAY + timedelta(days=1))  # future
    _note(db, user, note_date=None)  # no date
    _note(db, user, archived=True)  # archived
    _note(db, user, sent=NOW)  # already sent

    disabled = _user(db, "disabled", enabled=False)
    _note(db, disabled)
    unlinked = _user(db, "unlinked", chat=None)
    _note(db, unlinked)
    db.commit()

    ids = {n.id for n in due_notes(db, TODAY)}
    assert ids == {due_today.id, overdue.id}


def test_deliver_sends_once_and_is_idempotent(db):
    user = _user(db)
    note = _note(db, user, note_date=TODAY)
    db.commit()

    send = _Recorder()
    assert deliver_due_reminders(db, now=NOW, send=send) == 1
    assert len(send.calls) == 1
    assert send.calls[0][0] == "123"

    db.refresh(note)
    assert note.reminder_sent_at is not None

    # A second run must not send again.
    assert deliver_due_reminders(db, now=NOW, send=send) == 0
    assert len(send.calls) == 1


def test_deliver_releases_claim_on_failure(db):
    user = _user(db)
    note = _note(db, user, note_date=TODAY)
    db.commit()

    failing = _Recorder(fail=True)
    assert deliver_due_reminders(db, now=NOW, send=failing) == 0
    db.refresh(note)
    assert note.reminder_sent_at is None  # claim released → retryable

    ok = _Recorder()
    assert deliver_due_reminders(db, now=NOW, send=ok) == 1
    assert len(ok.calls) == 1
    assert ok.calls[0] == ("123", _reminder_text("T", TODAY))


def test_run_reminder_tick_uses_session_factory(make_session, monkeypatch):
    engine, Session = make_session
    setup = Session()
    user = _user(setup)
    _note(setup, user, note_date=TODAY)
    setup.commit()
    setup.close()

    sent = []
    monkeypatch.setattr(reminders, "SessionLocal", Session)
    monkeypatch.setattr(reminders, "send_message", lambda chat_id, text: sent.append(chat_id))

    assert run_reminder_tick() == 1
    assert sent == ["123"]
