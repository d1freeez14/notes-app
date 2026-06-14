import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .reminders import run_reminder_tick
from .routers import account as account_router
from .routers import auth as auth_router
from .routers import notes as notes_router
from .routers import tags as tags_router

# Surface app-level INFO logs (e.g. reminder deliveries) under uvicorn, which
# otherwise leaves the root logger without a handler.
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def _reminder_loop(interval: int) -> None:
    while True:
        try:
            delivered = await asyncio.to_thread(run_reminder_tick)
            if delivered:
                logger.info("Delivered %d reminder(s)", delivered)
        except Exception:  # pragma: no cover - defensive: never let the loop die
            logger.exception("Reminder tick failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    task: asyncio.Task[None] | None = None
    if settings.telegram_bot_token and settings.reminder_poll_seconds > 0:
        logger.info("Reminder scheduler enabled (every %ss)", settings.reminder_poll_seconds)
        task = asyncio.create_task(_reminder_loop(settings.reminder_poll_seconds))
    else:
        logger.info("Reminder scheduler disabled (no TELEGRAM_BOT_TOKEN)")
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="Notes API", version="0.1.0", lifespan=lifespan)

_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


app.include_router(auth_router.router, prefix="/api")
app.include_router(account_router.router, prefix="/api")
app.include_router(notes_router.router, prefix="/api")
app.include_router(tags_router.router, prefix="/api")
