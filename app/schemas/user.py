from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.phones import Phone
from app.texts import NulFreeStr

MAX_EMAIL_LENGTH = 254
# Argon2id is deliberately expensive, so the input it hashes is capped.
MAX_PASSWORD_LENGTH = 128


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=MAX_EMAIL_LENGTH)
    password: NulFreeStr = Field(min_length=8, max_length=MAX_PASSWORD_LENGTH)
    full_name: NulFreeStr = Field(min_length=1, max_length=100)
    phone: Phone


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    phone: str
    role: str
    
    
class LoginRequest(BaseModel):
    email: EmailStr = Field(max_length=MAX_EMAIL_LENGTH)
    # No minimum: a short password is a wrong password (401), not a bad request.
    # No NUL check either: accounts registered before that rule must still log in.
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)
    
class DeleteAccountRequest(BaseModel):
    # As in LoginRequest: no NUL check, so an old password with NUL still matches.
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)
    
class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=MAX_PASSWORD_LENGTH)
    new_password: NulFreeStr = Field(min_length=8, max_length=MAX_PASSWORD_LENGTH)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"