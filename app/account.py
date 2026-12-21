import logging
import secrets
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.dependencies import lock_active_user
from app.models import Appointment, User
from app.security import hash_password

logger = logging.getLogger("app.account")

DELETED_NAME = "Deleted user"
TEMPORARY_PASSWORD_LENGTH = 12
# Letters and digits without the ones that look alike: 0 O 1 l I.
TEMPORARY_PASSWORD_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class NoActiveAccountError(Exception):
    """The email has no account, or its account is inactive or deleted."""


def anonymize_user(user: User) -> None:
    """Overwrite the personal data in the row; the id keeps the appointments linked."""
    # .invalid is reserved and EmailStr rejects it: unique, never real, never usable.
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.full_name = DELETED_NAME
    # Empty, as there is no CHECK on users.phone; a future format CHECK must allow it.
    user.phone = ""
    # A valid hash of a secret nobody keeps, so no password can ever match it.
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.active = False


def delete_account(db: Session, user: User, now: datetime) -> None:
    """Cancel the user's future appointments and anonymize them, all or nothing."""
    try:
        # Waits for a booking of this user in progress, and stops a second deletion.
        lock_active_user(db, user.id)
        db.execute(
            update(Appointment)
            .where(
                Appointment.user_id == user.id,
                Appointment.status == "confirmed",
                Appointment.starts_at > now,
            )
            .values(status="cancelled")
        )
        anonymize_user(user)
        db.commit()
    except Exception:
        db.rollback()
        raise


def find_active_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.active:
        raise NoActiveAccountError
    return user


def reset_password(db: Session, email: str) -> str:
    """Set a random temporary password and return it; it is not kept anywhere else."""
    password = "".join(
        secrets.choice(TEMPORARY_PASSWORD_ALPHABET)
        for _ in range(TEMPORARY_PASSWORD_LENGTH)
    )
    try:
        user = find_active_user(db, email)
        # As in delete_account: the account may be being deleted at the same time.
        lock_active_user(db, user.id)
        user.password_hash = hash_password(password)
        db.commit()
    except HTTPException:  # How lock_active_user reports an inactive account.
        db.rollback()
        raise NoActiveAccountError from None
    except Exception:
        db.rollback()
        raise
    logger.info("temporary password set for user %s", user.id)
    return password
