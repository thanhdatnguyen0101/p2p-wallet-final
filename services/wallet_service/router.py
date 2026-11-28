import logging
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.concurrency import run_in_threadpool

from ..common.config import USER_SERVICE_URL
from ..common.http_client import call_service
from ..common.security import CurrentUser, get_caller, get_current_admin_user, get_current_user, require_internal
from . import database as repo
from .model import LedgerEntry, TransferExecute, TransferResult, Wallet, WalletCreate, WalletPublic

logger = logging.getLogger("wallet-service")
router = APIRouter()


async def attach_usernames(wallets: List[dict]) -> List[dict]:
    ids = sorted({w["user_id"] for w in wallets})
    if not ids:
        return wallets
    status, data = await call_service(
        "POST", f"{USER_SERVICE_URL}/api/internal/users/batch", json={"ids": ids}, internal=True
    )
    names = {u["id"]: u["username"] for u in data.get("users", [])} if status == 200 else {}
    for wallet in wallets:
        wallet["username"] = names.get(wallet["user_id"])
    return wallets


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "wallet-service", "status": "ok"}


@router.get("/api/wallets/me", response_model=Wallet, tags=["Ví"])
def my_wallet(user: CurrentUser = Depends(get_current_user)):
    wallet = repo.fetch_wallet_by_user(user.id)
    if not wallet:
        raise HTTPException(status_code=404, detail="Tài khoản chưa có ví")
    wallet["username"] = user.username
    return wallet


@router.get("/api/wallets/me/ledger", response_model=List[LedgerEntry], tags=["Ví"])
def my_ledger(user: CurrentUser = Depends(get_current_user)):
    wallet = repo.fetch_wallet_by_user(user.id)
    if not wallet:
        raise HTTPException(status_code=404, detail="Tài khoản chưa có ví")
    return repo.fetch_ledger(wallet_id=wallet["id"])


@router.get(
    "/api/wallets/{wallet_id}",
    response_model=Union[Wallet, WalletPublic],
    tags=["Ví"],
    summary="Tra cứu ví: người khác chỉ thấy tên chủ ví, chủ ví/admin/service nội bộ thấy số dư",
)
async def get_wallet(wallet_id: int = Path(..., gt=0), caller: Optional[CurrentUser] = Depends(get_caller)):
    wallet = await run_in_threadpool(repo.fetch_wallet, wallet_id)
    if not wallet:
        raise HTTPException(status_code=404, detail="Ví không tồn tại")
    if caller is None or caller.is_admin or caller.id == wallet["user_id"]:
        return Wallet(**wallet)
    (wallet,) = await attach_usernames([wallet])
    return WalletPublic(id=wallet["id"], username=wallet["username"])


@router.get("/api/admin/wallets", response_model=List[Wallet], tags=["Admin"])
async def admin_wallets(admin: CurrentUser = Depends(get_current_admin_user)):
    return await attach_usernames(await run_in_threadpool(repo.fetch_all_wallets))


@router.get("/api/admin/ledger", response_model=List[LedgerEntry], tags=["Admin"])
def admin_ledger(
    wallet_id: Optional[int] = Query(None, gt=0),
    admin: CurrentUser = Depends(get_current_admin_user),
):
    return repo.fetch_ledger(wallet_id=wallet_id)


@router.post("/api/internal/wallets", status_code=201, response_model=Wallet, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def internal_create_wallet(payload: WalletCreate):
    wallet = repo.create_wallet(payload.user_id, payload.initial_balance)
    logger.info("Tạo ví #%s cho user #%s", wallet["id"], payload.user_id)
    return wallet


@router.get("/api/internal/wallets/by-user/{user_id}", response_model=Wallet, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def internal_wallet_by_user(user_id: int = Path(..., gt=0)):
    wallet = repo.fetch_wallet_by_user(user_id)
    if not wallet:
        raise HTTPException(status_code=404, detail="Người dùng chưa có ví")
    return wallet


@router.delete("/api/internal/wallets/by-user/{user_id}", tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def internal_delete_wallet(user_id: int = Path(..., gt=0)):
    repo.delete_wallet_by_user(user_id)
    return {"message": "Đã xoá ví"}


@router.get(
    "/api/internal/ledger/by-transaction/{transaction_id}",
    response_model=List[LedgerEntry],
    tags=["Nội bộ"],
    dependencies=[Depends(require_internal)],
)
def internal_ledger_by_transaction(transaction_id: int = Path(..., gt=0)):
    return repo.fetch_ledger(transaction_id=transaction_id)


@router.post("/api/internal/transfer-execute", response_model=TransferResult, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def internal_transfer_execute(payload: TransferExecute):
    result = repo.execute_transfer(
        payload.sender_wallet_id, payload.receiver_wallet_id, payload.amount, payload.transaction_id, payload.timestamp
    )
    logger.info(
        "Ghi sổ GD #%s: ví #%s -%s, ví #%s +%s%s",
        payload.transaction_id, payload.sender_wallet_id, payload.amount, payload.receiver_wallet_id, payload.amount,
        " (đã ghi trước đó)" if result["already_applied"] else "",
    )
    return result
