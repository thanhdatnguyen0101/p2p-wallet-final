from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

USERNAME_PATTERN = r"^[A-Za-z0-9_.]+$"


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class StrictModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class UserBase(StrictModel):
    username: str = Field(..., min_length=3, max_length=30, pattern=USERNAME_PATTERN, examples=["sinhvien_demo"])
    email: EmailStr = Field(..., examples=["sinhvien@example.com"])
    full_name: Optional[str] = Field(None, max_length=100, examples=["Nguyễn Văn A"])


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=128, examples=["matkhau123"])


class AdminUserCreate(UserCreate):
    initial_balance: int = Field(1_000_000, ge=0, le=10_000_000_000)


class AdminUserUpdate(StrictModel):
    username: Optional[str] = Field(None, min_length=3, max_length=30, pattern=USERNAME_PATTERN)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, min_length=6, max_length=128)
    disabled: Optional[bool] = None


class User(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    role: Literal["user", "admin"]
    disabled: bool
    created_at: str


class UserPublic(BaseModel):
    id: int
    username: str
    email: str


class ForgotPasswordRequest(StrictModel):
    email: EmailStr


class ResetPasswordRequest(StrictModel):
    email: EmailStr
    otp_code: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=6, max_length=128)


class UserBatchRequest(BaseModel):
    ids: List[int] = Field(..., max_length=500)


class UserBatchResponse(BaseModel):
    users: List[UserPublic]


class Message(BaseModel):
    message: str
