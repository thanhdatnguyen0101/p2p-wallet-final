from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ContactCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    wallet_id: int = Field(..., gt=0, examples=[2])
    nickname: str = Field(..., min_length=1, max_length=50, examples=["Bình - bạn cùng phòng"])


class ContactUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    nickname: str = Field(..., min_length=1, max_length=50)


class Contact(BaseModel):
    id: int
    wallet_id: int
    nickname: str
    wallet_owner: Optional[str] = None
    created_at: str
