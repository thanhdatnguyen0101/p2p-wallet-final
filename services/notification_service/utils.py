import hashlib
import logging
from typing import Dict, List, Optional, Tuple

import httpx
from fastapi import WebSocket

from ..common.config import EMAIL_API_KEY, EMAIL_PROVIDER_URL, now_text
from ..common.db import Database
from .model import EmailNotification

logger = logging.getLogger("notification-service")
db = Database("notification_service.db", "notification_service.sql")


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def build_provider_payload(notification: EmailNotification) -> dict:
    return {"to": notification.recipient, "subject": notification.subject, "content": notification.message}


def log_email(idempotency_key: str, notification: EmailNotification, status: str, message_id: Optional[str] = None, detail: Optional[str] = None) -> None:
    with db.write() as conn:
        conn.execute(
            "INSERT INTO email_logs (idempotency_key, message_id, recipient, subject, status, detail, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(idempotency_key) DO UPDATE SET message_id = excluded.message_id, status = excluded.status,"
            " detail = excluded.detail, updated_at = excluded.updated_at",
            (idempotency_key, message_id, notification.recipient, notification.subject, status, detail, now_text(), now_text()),
        )


def send_email(notification: EmailNotification, idempotency_key: str) -> Tuple[int, str]:
    try:
        response = httpx.post(
            f"{EMAIL_PROVIDER_URL}/api/send",
            json=build_provider_payload(notification),
            headers={"X-API-Key": EMAIL_API_KEY, "Idempotency-Key": idempotency_key},
            timeout=5.0,
        )
    except httpx.RequestError:
        log_email(idempotency_key, notification, "FAILED", detail="Email provider is unavailable")
        logger.warning("Email provider không phản hồi (%s)", idempotency_key)
        return 503, "Email provider is unavailable"
    if response.status_code == 200:
        message_id = response.json().get("message_id")
        log_email(idempotency_key, notification, "SENT", message_id=message_id)
        logger.info("Đã gửi email %s tới %s", message_id, notification.recipient)
        return 200, message_id
    mapping = {401: (502, "Email provider authentication failed"), 429: (503, "Email provider rate limit exceeded")}
    code, detail = mapping.get(response.status_code, (502 if response.status_code >= 500 else 400, f"Provider error {response.status_code}"))
    log_email(idempotency_key, notification, "FAILED", detail=detail)
    logger.warning("Gửi email thất bại: %s", detail)
    return code, detail


class ConnectionManager:
    def __init__(self) -> None:
        self.active: Dict[int, List[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active.setdefault(user_id, []).append(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        sockets = self.active.get(user_id, [])
        if websocket in sockets:
            sockets.remove(websocket)
        if not sockets:
            self.active.pop(user_id, None)

    async def send_to_user(self, user_id: int, message: dict) -> int:
        sent = 0
        for websocket in list(self.active.get(user_id, [])):
            try:
                await websocket.send_json(message)
                sent += 1
            except Exception:
                self.disconnect(user_id, websocket)
        return sent


manager = ConnectionManager()
