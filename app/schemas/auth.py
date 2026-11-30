from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str = Field(min_length=1, max_length=120)
    middle_name: str | None = Field(default=None, max_length=120)
    group_id: int | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    remember: bool = True


class UserOut(BaseModel):
    id: int
    email: EmailStr
    first_name: str
    last_name: str
    middle_name: str | None
    full_name: str
    role: str
    group_id: int | None
    group_name: str | None


class MessageOut(BaseModel):
    message: str
