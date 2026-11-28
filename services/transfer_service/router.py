import hashlib
import json
import logging
from typing import Awaitable, Callable, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Path, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from ..common.config import NOTIFICATION_SERVICE_URL, WALLET_SERVICE_URL, now_text
from ..common.http_client import call_service
from ..common.logging_utils import request_id_var
from ..common.security import CurrentUser, get_current_admin_user, get_current_user, require_internal
from . import utils as repo
from .model import IDEMPOTENCY_KEY, ConfirmRequest, ReconcileReport, Transaction, TransferConfirmed, TransferCreated, TransferRequest

logger = logging.getLogger("transfer-service")
router = APIRouter()
PROCESSING_STALE_SECONDS = 60


async def run_idempotent(user: CurrentUser, key: Optional[str], endpoint: str, body: dict, handler: Callable[[], Awaitable[dict]], success_code: int):
    if not key:
        return JSONResponse(status_code=success_code, content=await handler(), headers={"X-Request-ID": request_id_var.get()})
    request_hash = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()
    state, stored = await run_in_threadpool(repo.begin_idempotent, user.id, key, endpoint, request_hash)
    if state == "replay":
        logger.info("Idempotency-Key %s: trả lại kết quả đã lưu", key)
        return JSONResponse(status_code=stored[0], content=stored[1], headers={"Idempotent-Replayed": "true", "X-Request-ID": request_id_var.get()})
    if state == "conflict":
        raise HTTPException(status_code=409, detail="Idempotency-Key này đã được dùng cho một yêu cầu khác")
    if state == "in_progress":
        raise HTTPException(status_code=409, detail="Yêu cầu với Idempotency-Key này đang được xử lý")
    try:
        result = await handler()
    except HTTPException as exc:
        if exc.status_code < 500:
            await run_in_threadpool(repo.finish_idempotent, user.id, key, exc.status_code, {"error": exc.detail})
        else:
            await run_in_threadpool(repo.release_idempotent, user.id, key)
        raise
    await run_in_threadpool(repo.finish_idempotent, user.id, key, success_code, result)
    return JSONResponse(status_code=success_code, content=result, headers={"X-Request-ID": request_id_var.get()})


async def get_wallet(wallet_id: int, role: str) -> dict:
    status, data = await call_service("GET", f"{WALLET_SERVICE_URL}/api/wallets/{wallet_id}", internal=True)
    if status == 404:
        raise HTTPException(status_code=404, detail=f"Ví {role} #{wallet_id} không tồn tại")
    if status != 200:
        raise HTTPException(status_code=503, detail=data.get("error", "Wallet Service không phản hồi"))
    return data


async def publish_success(tx: dict, result: dict) -> None:
    status, data = await call_service(
        "POST",
        f"{NOTIFICATION_SERVICE_URL}/api/internal/events/transfer-completed",
        json={
            "transaction_id": tx["id"],
            "sender_user_id": tx["sender_user_id"],
            "receiver_user_id": tx["receiver_user_id"],
            "sender_wallet_id": tx["sender_wallet_id"],
            "receiver_wallet_id": tx["receiver_wallet_id"],
            "amount": tx["amount"],
            "sender_balance_after": result.get("sender_balance_after", 0),
            "receiver_balance_after": result.get("receiver_balance_after", 0),
        },
        internal=True,
    )
    if status != 202:
        logger.warning("Không gửi được sự kiện GD #%s tới Notification (%s)", tx["id"], status)


async def reconcile_once() -> dict:
    report = {"expired": await run_in_threadpool(repo.expire_pending), "checked": 0, "resolved_success": 0, "resolved_failed": 0}
    for tx in await run_in_threadpool(repo.stale_processing, PROCESSING_STALE_SECONDS):
        report["checked"] += 1
        status, data = await call_service(
            "GET", f"{WALLET_SERVICE_URL}/api/internal/ledger/by-transaction/{tx['id']}", internal=True
        )
        if status != 200:
            continue
        entries = data.get("data", [])
        if entries:
            await run_in_threadpool(repo.set_status, tx["id"], "SUCCESS", "PROCESSING", None)
            after = {e["type"]: e["balance_after"] for e in entries}
            await publish_success(tx, {"sender_balance_after": after.get("DEBIT", 0), "receiver_balance_after": after.get("CREDIT", 0)})
            report["resolved_success"] += 1
        else:
            await run_in_threadpool(repo.set_status, tx["id"], "FAILED", "PROCESSING", "Đối soát: Wallet chưa ghi sổ")
            report["resolved_failed"] += 1
        logger.info("Đối soát GD #%s -> %s", tx["id"], "SUCCESS" if entries else "FAILED")
    return report


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "transfer-service", "status": "ok"}


@router.get("/api/transactions", response_model=List[Transaction], tags=["Giao dịch"])
async def my_transactions(limit: int = Query(50, ge=1, le=200), user: CurrentUser = Depends(get_current_user)):
    await run_in_threadpool(repo.expire_pending)
    return await run_in_threadpool(repo.list_transactions, user.id, limit)


@router.get("/api/transactions/{tx_id}", response_model=Transaction, tags=["Giao dịch"])
def get_transaction(tx_id: int = Path(..., gt=0), user: CurrentUser = Depends(get_current_user)):
    tx = repo.get_transaction(tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Giao dịch không tồn tại")
    if not user.is_admin and user.id not in (tx["sender_user_id"], tx["receiver_user_id"]):
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem giao dịch này")
    return tx


@router.post("/api/transfers", status_code=201, response_model=TransferCreated, tags=["Giao dịch"])
async def create_transfer(
    payload: TransferRequest,
    idempotency_key: str = Header(..., **IDEMPOTENCY_KEY),
    user: CurrentUser = Depends(get_current_user),
):
    async def handler() -> dict:
        sender = await get_wallet(payload.sender_wallet_id, "người gửi")
        if sender["user_id"] != user.id:
            raise HTTPException(status_code=403, detail="Bạn chỉ được chuyển tiền từ ví của chính mình")
        receiver = await get_wallet(payload.receiver_wallet_id, "người nhận")
        if sender["balance"] < payload.amount:
            raise HTTPException(status_code=400, detail="Số dư ví không đủ")
        tx = await run_in_threadpool(
            repo.create_pending, sender["id"], receiver["id"], user.id, receiver["user_id"], payload.amount
        )
        status, otp = await call_service(
            "POST",
            f"{NOTIFICATION_SERVICE_URL}/api/internal/otp/generate",
            json={"purpose": "TRANSACTION", "transaction_id": tx["id"], "email": user.email},
            internal=True,
        )
        if status != 201:
            await run_in_threadpool(repo.set_status, tx["id"], "FAILED", "PENDING", "Không tạo được OTP")
            raise HTTPException(status_code=503, detail=f"Không tạo được mã OTP, giao dịch #{tx['id']} đã bị huỷ")
        logger.info("Tạo GD #%s: ví #%s -> ví #%s, %s VND", tx["id"], sender["id"], receiver["id"], payload.amount)
        result = {"transaction_id": tx["id"], "status": "PENDING", "created_at": tx["created_at"], "expires_at": otp["expires_at"]}
        if otp.get("demo_otp"):
            result["demo_otp"] = otp["demo_otp"]
        return result

    return await run_idempotent(user, idempotency_key, "create_transfer", payload.model_dump(), handler, 201)


@router.post("/api/transfers/{tx_id}/confirm", response_model=TransferConfirmed, tags=["Giao dịch"])
async def confirm_transfer(
    payload: ConfirmRequest,
    background_tasks: BackgroundTasks,
    tx_id: int = Path(..., gt=0),
    idempotency_key: Optional[str] = Header(None, **IDEMPOTENCY_KEY),
    user: CurrentUser = Depends(get_current_user),
):
    async def handler() -> dict:
        tx = await run_in_threadpool(repo.get_transaction, tx_id)
        if not tx:
            raise HTTPException(status_code=404, detail="Giao dịch không tồn tại")
        if tx["sender_user_id"] != user.id:
            raise HTTPException(status_code=403, detail="Bạn chỉ được xác nhận giao dịch của chính mình")
        if tx["status"] == "PENDING" and repo.is_expired(tx):
            await run_in_threadpool(repo.set_status, tx_id, "FAILED", "PENDING", "OTP hết hạn")
            raise HTTPException(status_code=410, detail="Giao dịch đã hết hạn xác nhận OTP")
        claimed = await run_in_threadpool(repo.set_status, tx_id, "PROCESSING", "PENDING", None)
        if not claimed:
            current = await run_in_threadpool(repo.get_transaction, tx_id)
            messages = {
                "SUCCESS": "Giao dịch này đã được hoàn tất trước đó",
                "FAILED": "Giao dịch đã thất bại hoặc hết hạn, không thể xác nhận",
                "PROCESSING": "Giao dịch đang được xử lý, vui lòng không gửi lại",
            }
            raise HTTPException(status_code=409, detail=messages.get(current["status"], "Không thể xác nhận giao dịch"))

        v_status, verify = await call_service(
            "POST",
            f"{NOTIFICATION_SERVICE_URL}/api/internal/otp/verify",
            json={"purpose": "TRANSACTION", "transaction_id": tx_id, "code": payload.code},
            internal=True,
        )
        if v_status != 200:
            if v_status in (400, 503):
                await run_in_threadpool(repo.set_status, tx_id, "PENDING", "PROCESSING", None)
            else:
                await run_in_threadpool(repo.set_status, tx_id, "FAILED", "PROCESSING", verify.get("error"))
            raise HTTPException(status_code=v_status, detail=verify.get("error", "Mã OTP không hợp lệ"))

        w_status, result = await call_service(
            "POST",
            f"{WALLET_SERVICE_URL}/api/internal/transfer-execute",
            json={
                "sender_wallet_id": tx["sender_wallet_id"],
                "receiver_wallet_id": tx["receiver_wallet_id"],
                "amount": tx["amount"],
                "transaction_id": tx_id,
                "timestamp": now_text(),
            },
            internal=True,
        )
        if w_status in (400, 404):
            await run_in_threadpool(repo.set_status, tx_id, "FAILED", "PROCESSING", result.get("error"))
            raise HTTPException(status_code=w_status, detail=result.get("error", "Không thực hiện được giao dịch"))
        if w_status != 200:
            logger.warning("GD #%s chưa rõ kết quả ghi sổ, chờ đối soát", tx_id)
            raise HTTPException(status_code=503, detail="Wallet Service không phản hồi, giao dịch sẽ được đối soát tự động")

        await run_in_threadpool(repo.set_status, tx_id, "SUCCESS", "PROCESSING", None)
        background_tasks.add_task(publish_success, tx, result)
        logger.info("GD #%s thành công", tx_id)
        return {"transaction_id": tx_id, "status": "SUCCESS", "sender_balance_after": result["sender_balance_after"]}

    return await run_idempotent(user, idempotency_key, f"confirm_transfer:{tx_id}", payload.model_dump(), handler, 200)


@router.get("/api/admin/transactions", response_model=List[Transaction], tags=["Admin"])
async def admin_transactions(limit: int = Query(200, ge=1, le=1000), admin: CurrentUser = Depends(get_current_admin_user)):
    await run_in_threadpool(repo.expire_pending)
    return await run_in_threadpool(repo.list_transactions, None, limit)


@router.post("/api/admin/reconcile", response_model=ReconcileReport, tags=["Admin"])
async def admin_reconcile(admin: CurrentUser = Depends(get_current_admin_user)):
    return await reconcile_once()


@router.get("/api/internal/transactions/count", tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def internal_count(wallet_id: int = Query(..., gt=0)):
    return {"wallet_id": wallet_id, "count": repo.count_for_wallet(wallet_id)}
