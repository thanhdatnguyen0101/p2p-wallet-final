import logging
import secrets
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from ..common.config import EMAIL_API_KEY, OTP_MAX_ATTEMPTS, OTP_TTL_MINUTES, SHOW_DEMO_OTP, USER_SERVICE_URL, now_text
from ..common.http_client import call_service
from ..common.security import CurrentUser, decode_token, get_current_admin_user, require_internal
from .model import EmailNotification, EmailStatusEvent, OtpGenerate, OtpGenerated, OtpVerified, OtpVerify, TransferEvent
from .utils import db, hash_code, manager, send_email

logger = logging.getLogger("notification-service")
router = APIRouter()
ws_router = APIRouter()


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "notification-service", "status": "ok", "websocket_clients": sum(len(v) for v in manager.active.values())}


@router.post("/api/internal/otp/generate", status_code=201, response_model=OtpGenerated, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def generate_otp(payload: OtpGenerate, background_tasks: BackgroundTasks):
    code = f"{secrets.randbelow(1_000_000):06d}"
    expires_at = now_text(OTP_TTL_MINUTES)
    with db.write() as conn:
        if payload.purpose == "TRANSACTION":
            conn.execute(
                "UPDATE otp_codes SET is_used = 1 WHERE purpose = 'TRANSACTION' AND transaction_id = ? AND is_used = 0",
                (payload.transaction_id,),
            )
        else:
            conn.execute(
                "UPDATE otp_codes SET is_used = 1 WHERE purpose = 'FORGOT_PASSWORD' AND LOWER(email) = LOWER(?) AND is_used = 0",
                (payload.email,),
            )
        cur = conn.execute(
            "INSERT INTO otp_codes (purpose, transaction_id, email, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (payload.purpose, payload.transaction_id, payload.email, hash_code(code), expires_at, now_text()),
        )
    otp_id = cur.lastrowid
    if payload.purpose == "TRANSACTION":
        subject = f"[{code}] Mã xác thực giao dịch #{payload.transaction_id}"
        body = f"Mã OTP xác nhận giao dịch #{payload.transaction_id} của bạn là: {code}\nMã có hiệu lực {OTP_TTL_MINUTES} phút. Không chia sẻ mã cho bất kỳ ai."
    else:
        subject = f"[{code}] Mã khôi phục mật khẩu P2P Wallet Transfer"
        body = f"Mã OTP đặt lại mật khẩu của bạn là: {code}\nMã có hiệu lực {OTP_TTL_MINUTES} phút. Nếu không phải bạn yêu cầu, hãy bỏ qua email này."
    background_tasks.add_task(send_email, EmailNotification(recipient=payload.email, subject=subject, message=body), f"otp-{otp_id}")
    logger.info("Sinh OTP #%s (%s)", otp_id, payload.purpose)
    return {"otp_id": otp_id, "expires_at": expires_at, "demo_otp": code if SHOW_DEMO_OTP else None}


@router.post("/api/internal/otp/verify", response_model=OtpVerified, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
def verify_otp(payload: OtpVerify):
    with db.write() as conn:
        if payload.purpose == "TRANSACTION":
            otp = conn.execute(
                "SELECT * FROM otp_codes WHERE purpose = 'TRANSACTION' AND transaction_id = ? ORDER BY id DESC LIMIT 1",
                (payload.transaction_id,),
            ).fetchone()
        else:
            otp = conn.execute(
                "SELECT * FROM otp_codes WHERE purpose = 'FORGOT_PASSWORD' AND LOWER(email) = LOWER(?) ORDER BY id DESC LIMIT 1",
                (payload.email,),
            ).fetchone()
        if not otp or otp["is_used"]:
            result = (409, "Mã OTP không còn hiệu lực")
        elif otp["expires_at"] < now_text():
            conn.execute("UPDATE otp_codes SET is_used = 1 WHERE id = ?", (otp["id"],))
            result = (410, f"Mã OTP đã hết hạn (quá {OTP_TTL_MINUTES} phút)")
        elif not secrets.compare_digest(otp["code_hash"], hash_code(payload.code)):
            attempts = otp["attempts"] + 1
            locked = attempts >= OTP_MAX_ATTEMPTS
            conn.execute("UPDATE otp_codes SET attempts = ?, is_used = ? WHERE id = ?", (attempts, int(locked), otp["id"]))
            result = (429, f"Nhập sai OTP quá {OTP_MAX_ATTEMPTS} lần, mã đã bị huỷ") if locked else (
                400, f"Mã OTP không đúng, còn {OTP_MAX_ATTEMPTS - attempts} lần thử")
        else:
            conn.execute("UPDATE otp_codes SET is_used = 1 WHERE id = ?", (otp["id"],))
            result = (200, "Xác thực OTP thành công")
    if result[0] != 200:
        raise HTTPException(status_code=result[0], detail=result[1])
    return {"valid": True, "message": result[1]}


async def deliver_transfer_event(event: TransferEvent) -> None:
    status, data = await call_service(
        "POST", f"{USER_SERVICE_URL}/api/internal/users/batch",
        json={"ids": [event.sender_user_id, event.receiver_user_id]}, internal=True,
    )
    users = {u["id"]: u for u in data.get("users", [])} if status == 200 else {}
    sender_name = users.get(event.sender_user_id, {}).get("username", f"user #{event.sender_user_id}")
    receiver = users.get(event.receiver_user_id)
    await manager.send_to_user(event.receiver_user_id, {
        "type": "transfer_received",
        "transaction_id": event.transaction_id,
        "amount": event.amount,
        "from": sender_name,
        "balance_after": event.receiver_balance_after,
    })
    await manager.send_to_user(event.sender_user_id, {
        "type": "transfer_sent",
        "transaction_id": event.transaction_id,
        "amount": event.amount,
        "balance_after": event.sender_balance_after,
    })
    if receiver:
        await run_in_threadpool(
            send_email,
            EmailNotification(
                recipient=receiver["email"],
                subject=f"Bạn vừa nhận {event.amount:,} VND",
                message=f"Ví #{event.receiver_wallet_id} vừa nhận {event.amount:,} VND từ {sender_name} (giao dịch #{event.transaction_id}).\nSố dư hiện tại: {event.receiver_balance_after:,} VND.",
            ),
            f"receipt-{event.transaction_id}",
        )


@router.post("/api/internal/events/transfer-completed", status_code=202, tags=["Nội bộ"], dependencies=[Depends(require_internal)])
async def transfer_completed(event: TransferEvent, background_tasks: BackgroundTasks):
    background_tasks.add_task(deliver_transfer_event, event)
    return {"accepted": True}


@router.post("/webhooks/email-status", tags=["Webhook"])
def email_status_webhook(event: EmailStatusEvent, x_api_key: str = Header(...)):
    if not secrets.compare_digest(x_api_key, EMAIL_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")
    with db.write() as conn:
        conn.execute(
            "UPDATE email_logs SET status = ?, updated_at = ? WHERE message_id = ?",
            (event.status.upper(), now_text(), event.message_id),
        )
    logger.info("Webhook: email %s -> %s", event.message_id, event.status)
    return {"received": True}


@router.get("/api/admin/email-logs", tags=["Admin"])
def admin_email_logs(limit: int = Query(50, ge=1, le=500), admin: CurrentUser = Depends(get_current_admin_user)) -> List[dict]:
    with db.read() as conn:
        rows = conn.execute(
            "SELECT id, message_id, recipient, subject, status, detail, created_at, updated_at FROM email_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


@ws_router.websocket("/ws/notifications")
async def notifications_ws(websocket: WebSocket, token: str = Query(...)):
    try:
        user = decode_token(token)
    except HTTPException:
        await websocket.close(code=1008)
        return
    await manager.connect(user.id, websocket)
    logger.info("WebSocket: user #%s kết nối", user.id)
    try:
        await websocket.send_json({"type": "connected", "user_id": user.id})
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        manager.disconnect(user.id, websocket)
        logger.info("WebSocket: user #%s ngắt kết nối", user.id)
