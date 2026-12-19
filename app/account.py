import secrets
from datetime import datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.dependencies import lock_active_user
from app.models import Appointment, User
from app.security import hash_password

DELETED_NAME = "Deleted user"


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
