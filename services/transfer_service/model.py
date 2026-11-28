from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

MAX_TRANSFER_AMOUNT = 1_000_000_000
IDEMPOTENCY_KEY = dict(min_length=8, max_length=100, description="Khoá chống gửi trùng (ví dụ UUID v4), client tự sinh cho mỗi thao tác")


class TransferRequest(BaseModel):
    sender_wallet_id: int = Field(..., gt=0, examples=[1])
    receiver_wallet_id: int = Field(..., gt=0, examples=[2])
    amount: int = Field(..., gt=0, le=MAX_TRANSFER_AMOUNT, examples=[100000])
    note: Optional[str] = Field(None, max_length=200, examples=["Trả tiền cơm trưa"])

    @model_validator(mode="after")
    def check_different_wallets(self):
        if self.sender_wallet_id == self.receiver_wallet_id:
            raise ValueError("Không thể chuyển tiền cho chính mình")
        return self


class ConfirmRequest(BaseModel):
    code: str = Field(..., pattern=r"^\d{6}$", examples=["123456"])


class Transaction(BaseModel):
    id: int
    sender_wallet_id: int
    receiver_wallet_id: int
    sender_user_id: int
    receiver_user_id: int
    amount: int
    status: Literal["PENDING", "PROCESSING", "SUCCESS", "FAILED"]
    failure_reason: Optional[str] = None
    created_at: str
    updated_at: str


class TransferCreated(BaseModel):
    transaction_id: int
    status: Literal["PENDING"]
    created_at: str
    expires_at: str
    demo_otp: Optional[str] = None


class TransferConfirmed(BaseModel):
    transaction_id: int
    status: Literal["SUCCESS"]
    sender_balance_after: int


class ReconcileReport(BaseModel):
    expired: int
    checked: int
    resolved_success: int
    resolved_failed: int
