
from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Literal


class UserRegister(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    role: Literal["student", "examiner", "admin"]


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
