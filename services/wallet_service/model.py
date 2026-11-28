from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class WalletCreate(BaseModel):
    user_id: int = Field(..., gt=0)
    initial_balance: int = Field(0, ge=0, le=10_000_000_000)


class Wallet(BaseModel):
    id: int
    user_id: int
    balance: int
    currency: str
    username: Optional[str] = None


class WalletPublic(BaseModel):
    id: int
    username: Optional[str] = None


class LedgerEntry(BaseModel):
    id: int
    wallet_id: int
    transaction_id: int
    type: Literal["DEBIT", "CREDIT"]
    amount: int
    balance_after: int
    created_at: str


class TransferExecute(BaseModel):
    sender_wallet_id: int = Field(..., gt=0)
    receiver_wallet_id: int = Field(..., gt=0)
    amount: int = Field(..., gt=0)
    transaction_id: int = Field(..., gt=0)
    timestamp: str = Field(..., min_length=19, max_length=19)

    @model_validator(mode="after")
    def check_wallets(self):
        if self.sender_wallet_id == self.receiver_wallet_id:
            raise ValueError("Ví gửi và ví nhận phải khác nhau")
        return self


class TransferResult(BaseModel):
    status: str
    already_applied: bool
    sender_balance_after: int
    receiver_balance_after: int


class LedgerList(BaseModel):
    items: List[LedgerEntry]
