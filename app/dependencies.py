import jwt
from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.ids import MAX_ID
from app.models import User
from app.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="invalid or missing token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise _unauthorized()
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized()
    # A larger value does not fit the id column and would fail in the database.
    if user_id > MAX_ID:
        raise _unauthorized()
    user = db.get(User, user_id)
    # Same answer for both, so a token does not reveal whether the account exists.
    if user is None or not user.active:
        raise _unauthorized()
    return user

def lock_active_user(db: Session, user_id: int) -> None:
    """Lock the user's row until the commit, and check it is still active.

    get_current_user ran before this transaction's writes, so the account may
    have been deleted since. Same 401 as an invalid token.
    """
    active = db.scalar(select(User.active).where(User.id == user_id).with_for_update())
    if not active:
        raise _unauthorized()


def require_roles(*roles: str):
    allowed = {*roles, "admin"}

    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="not enough permissions",
            )
        return current_user

    return checker