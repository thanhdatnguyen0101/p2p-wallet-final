from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, model_validator

OTP_PATTERN = r"^\d{6}$"


class OtpGenerate(BaseModel):
    purpose: Literal["TRANSACTION", "FORGOT_PASSWORD"]
    email: EmailStr
    transaction_id: Optional[int] = Field(None, gt=0)

    @model_validator(mode="after")
    def check_target(self):
        if self.purpose == "TRANSACTION" and self.transaction_id is None:
            raise ValueError("OTP giao dịch cần transaction_id")
        return self


class OtpGenerated(BaseModel):
    otp_id: int
    expires_at: str
    demo_otp: Optional[str] = None


class OtpVerify(BaseModel):
    purpose: Literal["TRANSACTION", "FORGOT_PASSWORD"]
    code: str = Field(..., pattern=OTP_PATTERN)
    transaction_id: Optional[int] = Field(None, gt=0)
    email: Optional[EmailStr] = None

    @model_validator(mode="after")
    def check_target(self):
        if self.purpose == "TRANSACTION" and self.transaction_id is None:
            raise ValueError("Cần transaction_id")
        if self.purpose == "FORGOT_PASSWORD" and self.email is None:
            raise ValueError("Cần email")
        return self


class OtpVerified(BaseModel):
    valid: bool
    message: str


class EmailNotification(BaseModel):
    recipient: EmailStr
    subject: str
    message: str


class EmailStatusEvent(BaseModel):
    message_id: str
    status: str


class TransferEvent(BaseModel):
    transaction_id: int = Field(..., gt=0)
    sender_user_id: int = Field(..., gt=0)
    receiver_user_id: int = Field(..., gt=0)
    sender_wallet_id: int = Field(..., gt=0)
    receiver_wallet_id: int = Field(..., gt=0)
    amount: int = Field(..., gt=0)
    sender_balance_after: int
    receiver_balance_after: int
