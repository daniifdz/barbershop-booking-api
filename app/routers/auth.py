from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.account import delete_account
from app.dates import get_now
from app.rate_limit import limit_account_deletion, limit_login, limit_register, limit_password_change
from app.schemas.user import DeleteAccountRequest, UserCreate, UserRead, LoginRequest, Token, ChangePasswordRequest

from app.dependencies import get_current_user, lock_active_user

from app.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)

from sqlalchemy import select


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register", response_model=UserRead, status_code=status.HTTP_201_CREATED
)
def register(data: UserCreate, request: Request, db: Session = Depends(get_db)):
    limit_register(request)  # Before hashing, which is the expensive part.
    user = User(
        email=data.email.strip().lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="email already registered",
        )
    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(data:LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    login_succeeded = limit_login(request, email)
    user = db.scalar(select(User).where(User.email == email))
    
    password_hash = user.password_hash if user else DUMMY_HASH
    #ataque de temporización
    password_ok = verify_password(data.password, password_hash)

    # active is checked after hashing, so timing does not reveal a deactivated account.
    if user is None or not password_ok or not user.active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_succeeded()
    return Token(access_token=create_access_token(user.id))
    
    
@router.get("/me", response_model=UserRead)
def read_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.post(
    "/me/delete", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_me(
    data: DeleteAccountRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
) -> Response:
    # First, as it costs nothing: their profiles hold other people's appointments.
    if current_user.role != "client":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="barbers and admins cannot delete their account",
        )
    attempt_succeeded = limit_account_deletion(request, current_user.id)
    if not verify_password(data.password, current_user.password_hash):
        # 403, not 401: the token is valid, so clients must not drop the session.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="incorrect password"
        )
    attempt_succeeded()
    delete_account(db, current_user, now)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/me/password", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def change_my_password(
    data: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    attempt_succeeded = limit_password_change(request, current_user.id)
    if not verify_password(data.current_password, current_user.password_hash):
        # 403, not 401: the token is valid, so clients must not drop the session.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="incorrect password"
        )
    attempt_succeeded()
    if data.new_password == data.current_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="new password must be different from the current one",
        )
    # As in delete_account: the account may have been deleted since authentication.
    lock_active_user(db, current_user.id)
    current_user.password_hash = hash_password(data.new_password)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
