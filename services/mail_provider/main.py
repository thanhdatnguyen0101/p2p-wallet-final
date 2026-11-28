import html
import os
import time
from collections import deque
from typing import Deque, Dict, List, Optional
from uuid import uuid4

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field

from ..common.config import EMAIL_API_KEY, NOTIFICATION_WEBHOOK_URL, now_text
from ..common.logging_utils import make_request_context, setup_logging

logger = setup_logging("mock-mail")
RATE_LIMIT_PER_MINUTE = int(os.getenv("MAIL_RATE_LIMIT_PER_MINUTE", "60"))

app = FastAPI(
    title="MockMail - Email Provider giả lập",
    description="Nhà cung cấp email bên thứ ba giả lập (Unit 20): bắt buộc X-API-Key và Idempotency-Key, giới hạn tần suất, gọi webhook báo trạng thái.",
    version="1.0.0",
    dependencies=[Depends(make_request_context(logger))],
)

messages: List[dict] = []
results_by_key: Dict[str, dict] = {}
recent_requests: Deque[float] = deque()


class SendEmailRequest(BaseModel):
    to: EmailStr
    subject: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)


class SendEmailResponse(BaseModel):
    message_id: str
    status: str


def notify_webhook(message_id: str, status: str) -> None:
    try:
        httpx.post(
            NOTIFICATION_WEBHOOK_URL,
            json={"message_id": message_id, "status": status},
            headers={"X-API-Key": EMAIL_API_KEY},
            timeout=5.0,
        )
    except httpx.RequestError:
        logger.warning("Không gọi được webhook %s", NOTIFICATION_WEBHOOK_URL)


@app.get("/health", tags=["Health"])
async def health():
    return {"service": "mock-mail", "status": "ok"}


@app.post("/api/send", response_model=SendEmailResponse, tags=["Provider API"])
def send_email(
    payload: SendEmailRequest,
    background_tasks: BackgroundTasks,
    x_api_key: str = Header(...),
    idempotency_key: str = Header(..., min_length=1, max_length=100),
):
    if x_api_key != EMAIL_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    if idempotency_key in results_by_key:
        return results_by_key[idempotency_key]
    now = time.time()
    while recent_requests and now - recent_requests[0] > 60:
        recent_requests.popleft()
    if len(recent_requests) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many requests")
    recent_requests.append(now)
    message_id = f"msg_{uuid4().hex[:12]}"
    messages.append({
        "message_id": message_id,
        "to": payload.to,
        "subject": payload.subject,
        "content": payload.content,
        "received_at": now_text(),
    })
    result = {"message_id": message_id, "status": "queued"}
    results_by_key[idempotency_key] = result
    background_tasks.add_task(notify_webhook, message_id, "delivered")
    logger.info("Nhận email %s tới %s", message_id, payload.to)
    return result


@app.get("/api/messages", tags=["Hộp thư (demo/test)"])
def list_messages(to: Optional[EmailStr] = Query(None), limit: int = Query(20, ge=1, le=200)):
    items = [m for m in messages if to is None or m["to"].lower() == to.lower()]
    return list(reversed(items))[:limit]


@app.get("/inbox", response_class=HTMLResponse, include_in_schema=False)
def inbox(to: Optional[str] = None):
    items = [m for m in messages if not to or m["to"].lower() == to.lower()]
    rows = "".join(
        f"<tr><td>{html.escape(m['received_at'])}</td><td>{html.escape(m['to'])}</td>"
        f"<td><b>{html.escape(m['subject'])}</b><div class='c'>{html.escape(m['content'])}</div></td></tr>"
        for m in reversed(items[-100:])
    ) or "<tr><td colspan='3'>Chưa có email nào</td></tr>"
    return f"""<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta http-equiv="refresh" content="5">
<title>MockMail Inbox</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;background:#f6f7fb;color:#222}}
h1{{font-size:20px}} table{{border-collapse:collapse;width:100%;background:#fff}}
td,th{{border:1px solid #dde;padding:8px;vertical-align:top;font-size:14px}} th{{background:#e8f0fe;text-align:left}}
.c{{white-space:pre-wrap;color:#555;margin-top:4px}} form{{margin-bottom:12px}}</style></head><body>
<h1>MockMail – hộp thư giả lập (tự làm mới mỗi 5 giây)</h1>
<form><input name="to" placeholder="Lọc theo email" value="{html.escape(to or '')}"> <button>Lọc</button></form>
<table><tr><th>Thời gian</th><th>Người nhận</th><th>Nội dung</th></tr>{rows}</table></body></html>"""
