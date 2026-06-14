import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import hash_password, verify_password
from ..config import settings
from ..deps import get_current_user, get_db
from ..models import User
from ..rate_limit import (
    auth_rate_limit_key,
    check_auth_rate_limit,
    clear_auth_failures,
    record_auth_failure,
)
from ..schemas import (
    AccountOut,
    ChangePasswordIn,
    DeleteAccountIn,
    NotificationSettingsIn,
    OkOut,
    TelegramLinkIn,
)
from ..telegram import TelegramError, send_message

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/account", tags=["account"])


@router.post("/change-password", response_model=OkOut)
def change_password(
    request: Request,
    payload: ChangePasswordIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OkOut:
    rate_limit_key = auth_rate_limit_key(request, "change-password", user.id)
    check_auth_rate_limit(rate_limit_key)
    if not verify_password(payload.current_password, user.password_hash):
        record_auth_failure(rate_limit_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is wrong")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    clear_auth_failures(rate_limit_key)
    return OkOut()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    request: Request,
    payload: DeleteAccountIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    rate_limit_key = auth_rate_limit_key(request, "delete-account", user.id)
    check_auth_rate_limit(rate_limit_key)
    if not verify_password(payload.password, user.password_hash):
        record_auth_failure(rate_limit_key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Password is wrong")
    db.delete(user)
    db.commit()
    clear_auth_failures(rate_limit_key)


@router.get("/me", response_model=AccountOut)
def get_account(user: User = Depends(get_current_user)) -> User:
    return user


@router.put("/telegram", response_model=AccountOut)
def link_telegram(
    payload: TelegramLinkIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    user.telegram_chat_id = payload.telegram_chat_id  # already stripped + validated
    db.commit()
    db.refresh(user)
    return user


@router.delete("/telegram", response_model=AccountOut)
def unlink_telegram(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    # Without a chat there is nowhere to send, so unlinking also disables reminders.
    user.telegram_chat_id = None
    user.notifications_enabled = False
    db.commit()
    db.refresh(user)
    return user


@router.put("/notifications", response_model=AccountOut)
def set_notifications(
    payload: NotificationSettingsIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if payload.enabled and not user.telegram_chat_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Link Telegram before enabling notifications",
        )
    user.notifications_enabled = payload.enabled
    db.commit()
    db.refresh(user)
    return user


@router.post("/telegram/test", response_model=OkOut)
def send_test_message(
    request: Request,
    user: User = Depends(get_current_user),
) -> OkOut:
    if not user.telegram_chat_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Telegram is not linked")
    if not settings.telegram_bot_token:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Telegram bot token is not configured on the server",
        )
    # Reuse the auth limiter to cap how often test messages can be fired.
    rate_limit_key = auth_rate_limit_key(request, "telegram-test", user.id)
    check_auth_rate_limit(rate_limit_key)
    record_auth_failure(rate_limit_key)
    try:
        send_message(
            user.telegram_chat_id,
            "✅ Notes: Telegram is linked. Reminders will arrive here.",
        )
    except TelegramError as exc:
        # Log the detail; don't echo raw Telegram API text back to the client.
        logger.warning("Telegram test message failed for user %s: %s", user.id, exc)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Failed to send the Telegram message. Check the chat ID and try again.",
        ) from exc
    return OkOut()
