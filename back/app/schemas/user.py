from pydantic import BaseModel, EmailStr
from typing import Optional


class UserBase(BaseModel):
    email: EmailStr
    username: str
    password: Optional[str] = None  # For login/registration
    ph_no: str
    full_name: Optional[str] = None


class UserCreate(UserBase):
    password: str  # Required for registration


class UserUpdate(BaseModel):
    ph_no: str
    full_name: Optional[str] = None


class User(UserBase):
    id: int

    class Config:
        from_attributes = True


class UserInDB(UserBase):
    id: int
    is_active: bool = True

    class Config:
        from_attributes = True
