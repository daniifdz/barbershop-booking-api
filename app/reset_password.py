"""Set a temporary password for someone who forgot theirs.

Run by the admin: python -m app.reset_password <email>
"""

import argparse
import sys

from pydantic import ValidationError
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.account import NoActiveAccountError, find_active_user, reset_password
from app.database import get_session_factory
from app.logging_config import setup_logging


def fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 1


def show_target(db: Session, email: str) -> None:
    """Print where the script is connected and whose account it is, without credentials."""
    # From the open connection, so it is the real target whatever the URL looks like.
    server = db.connection().connection.dbapi_connection.info
    print(f"Server: {server.host}")
    print(f"Database: {server.dbname}")
    user = find_active_user(db, email)
    # repr escapes control characters: anyone can register with any name.
    print(f"Account: id {user.id}, {user.full_name!r}")


def confirm(email: str) -> bool:
    try:
        typed = input("Type the email again to confirm: ")
    except (EOFError, KeyboardInterrupt):
        return False
    return typed.strip().lower() == email.strip().lower()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.reset_password", description="Set a temporary password."
    )
    parser.add_argument("email")
    email = parser.parse_args(argv).email

    try:
        session_factory = get_session_factory()
    except (ValidationError, ArgumentError, ModuleNotFoundError):
        return fail("DATABASE_URL is missing or is not a valid postgresql:// URL")

    try:
        with session_factory() as db:
            show_target(db, email)
            db.rollback()  # No transaction left open while the admin types.
            if not confirm(email):
                return fail("not confirmed, nothing was changed")
            password = reset_password(db, email)
    except NoActiveAccountError:
        return fail("no active account with that email, nothing was changed")
    except SQLAlchemyError as error:
        # Only the type: the driver's message can include the database user.
        return fail(f"database error ({type(error).__name__}), run it again")

    print(f"Temporary password: {password}")
    return 0


if __name__ == "__main__":
    setup_logging()
    sys.exit(main())
