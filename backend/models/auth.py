"""
Auth models for AI Med Planner
"""
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime, timezone


class ClinicAuth(BaseModel):
    clinic_id: str
    email: EmailStr
    password_hash: str
    is_verified: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    clinic_id: str
    token: str
    clinic_name: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str
