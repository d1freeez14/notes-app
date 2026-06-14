# Notes

A personal Markdown notes app. Keep notes, tag them, search them, and pin some to a date so you can browse them on a calendar.

Each user has their own private space. Every note is a Markdown document with a live preview while editing.

## What's inside

- Log in / register (single-user-per-account — no sharing).
- CRUD for notes with Markdown preview.
- Tags with filtering.
- Full-text search across title and body.
- Optional date on a note + a calendar view.
- Optional Telegram reminders when a note's date arrives.

## Run it

Requirements: Docker with Compose.

```bash
make up          # start db + backend + frontend
make seed        # (optional) create a demo user with a few notes
```

Then open <http://localhost:5173>.

Demo credentials (after `make seed`):

- **username:** `demo`
- **password:** `demo1234`

## Telegram reminders

Get a Telegram message when a note's date arrives. Entirely optional — without a
bot token the app runs exactly as before; the reminder scheduler simply stays off.

Setup:

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Find your numeric chat id (message [@userinfobot](https://t.me/userinfobot), or
   send `/start` to your bot and read `chat.id`).
3. Start the stack with the token in your shell. `REMINDER_POLL_SECONDS` is optional
   (defaults to 60; lower it to demo faster):

   ```bash
   export TELEGRAM_BOT_TOKEN=123456:ABC...      # from BotFather
   export REMINDER_POLL_SECONDS=10              # optional, snappier demo
   make up
   ```

4. In the app: **Settings → Telegram reminders** → paste your chat id → **Link
   Telegram** → enable the toggle → **Send a test message** to confirm delivery.

Reminders fire once per note (idempotent), on the day `note_date` is reached in UTC.

### Prove it from the command line

`make seed` creates a note dated **today**. Pre-link the demo user so its reminder
fires automatically, then watch the scheduler deliver it:

```bash
export TELEGRAM_BOT_TOKEN=123456:ABC...
export REMINDER_POLL_SECONDS=10
export DEMO_TELEGRAM_CHAT_ID=<your chat id>
make up
make seed                         # demo user + a note due today, Telegram pre-linked
make logs                         # within ~10s: "Sent reminder for note ... / Delivered 1 reminder(s)"
```

Or trigger an immediate test message for the logged-in user via the API:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -d 'username=demo&password=demo1234' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST http://localhost:8000/api/account/telegram/test \
  -H "Authorization: Bearer $TOKEN"     # -> {"ok":true}, message lands in Telegram
```

## Common commands

```bash
make help        # list all targets
make logs        # tail logs
make test        # run backend tests
make down        # stop the stack
make clean       # stop and wipe the database volume
```

## Layout

- `backend/` — FastAPI + SQLAlchemy + Alembic, talks to Postgres.
- `frontend/` — React + Vite.
- `docker-compose.yml` — db + backend + frontend.
