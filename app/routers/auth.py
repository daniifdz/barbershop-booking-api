from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.rate_limit import limit_login, limit_register
from app.schemas.user import UserCreate, UserRead, LoginRequest, Token

from app.dependencies import get_current_user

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