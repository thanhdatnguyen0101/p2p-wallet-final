import asyncio
import json
import os
import time
import uuid
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from ..common.config import (
    EMAIL_PROVIDER_URL,
    FRONTEND_DIR,
    HTTP_TIMEOUT,
    NOTIFICATION_SERVICE_URL,
    PUBLIC_MAIL_URL,
    PUBLIC_WS_URL,
    TRANSFER_SERVICE_URL,
    USER_SERVICE_URL,
    WALLET_SERVICE_URL,
)
from ..common.logging_utils import request_id_var, setup_logging

logger = setup_logging("api-gateway")

SERVICES = {
    "user-service": USER_SERVICE_URL,
    "wallet-service": WALLET_SERVICE_URL,
    "transfer-service": TRANSFER_SERVICE_URL,
    "notification-service": NOTIFICATION_SERVICE_URL,
    "mock-mail": EMAIL_PROVIDER_URL,
}

ROUTES = [
    ("/api/auth", "user-service"),
    ("/api/users", "user-service"),
    ("/api/admin/users", "user-service"),
    ("/api/wallets", "wallet-service"),
    ("/api/admin/wallets", "wallet-service"),
    ("/api/admin/ledger", "wallet-service"),
    ("/api/transfers", "transfer-service"),
    ("/api/transactions", "transfer-service"),
    ("/api/admin/transactions", "transfer-service"),
    ("/api/admin/reconcile", "transfer-service"),
    ("/api/admin/email-logs", "notification-service"),
]

FORWARD_REQUEST_HEADERS = ("authorization", "content-type", "idempotency-key", "accept")
FORWARD_RESPONSE_HEADERS = ("content-type", "www-authenticate", "idempotent-replayed")

STATIC_FILES = {
    "": ("index.html", "text/html; charset=utf-8"),
    "index.html": ("index.html", "text/html; charset=utf-8"),
    "admin": ("admin.html", "text/html; charset=utf-8"),
    "admin.html": ("admin.html", "text/html; charset=utf-8"),
    "app.js": ("app.js", "application/javascript; charset=utf-8"),
    "style.css": ("style.css", "text/css; charset=utf-8"),
}

app = FastAPI(
    title="P2P Wallet Transfer API Gateway",
    description="Điểm vào duy nhất cho client: định tuyến tới các service, sinh X-Request-ID để truy vết, chặn API nội bộ, kiểm tra sức khoẻ toàn hệ thống.",
    version="3.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Request-ID"])
client: Optional[httpx.AsyncClient] = None


@app.on_event("startup")
async def startup():
    global client
    client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)
    logger.info("API Gateway sẵn sàng, định tuyến tới %s", ", ".join(SERVICES))


@app.on_event("shutdown")
async def shutdown():
    if client:
        await client.aclose()


def resolve(path: str) -> Optional[str]:
    matches = [(prefix, name) for prefix, name in ROUTES if path == prefix or path.startswith(prefix + "/")]
    if not matches:
        return None
    return max(matches, key=lambda m: len(m[0]))[1]


async def check(name: str, url: str) -> dict:
    started = time.perf_counter()
    try:
        res = await client.get(f"{url}/health", timeout=2.0)
        ok = res.status_code == 200
    except httpx.RequestError:
        ok = False
    return {"service": name, "status": "up" if ok else "down", "latency_ms": round((time.perf_counter() - started) * 1000, 1)}


@app.get("/health", tags=["Health"])
async def health():
    results = await asyncio.gather(*(check(name, url) for name, url in SERVICES.items()))
    overall = "ok" if all(r["status"] == "up" for r in results) else "degraded"
    return {"gateway": "ok", "overall": overall, "services": results}


@app.get("/config.js", include_in_schema=False)
async def config_js():
    config = {"wsUrl": PUBLIC_WS_URL, "mailUrl": PUBLIC_MAIL_URL}
    return Response(content=f"window.APP_CONFIG = {json.dumps(config)};", media_type="application/javascript")


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"], tags=["Proxy"])
async def proxy(path: str, request: Request):
    full_path = f"/api/{path}"
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    request_id_var.set(request_id)
    started = time.perf_counter()
    if full_path.startswith("/api/internal"):
        raise HTTPException(status_code=404, detail="Not Found")
    service = resolve(full_path)
    if service is None:
        raise HTTPException(status_code=404, detail="Không có service nào phục vụ đường dẫn này")
    headers = {k: v for k, v in request.headers.items() if k.lower() in FORWARD_REQUEST_HEADERS}
    headers["X-Request-ID"] = request_id
    headers["X-Forwarded-For"] = request.client.host if request.client else ""
    try:
        upstream = await client.request(
            request.method,
            f"{SERVICES[service]}{full_path}",
            params=request.query_params,
            content=await request.body(),
            headers=headers,
        )
    except httpx.RequestError:
        logger.warning("%s %s -> %s không phản hồi", request.method, full_path, service)
        return JSONResponse(
            status_code=503,
            content={"error": f"{service} hiện không khả dụng, vui lòng thử lại sau"},
            headers={"X-Request-ID": request_id},
        )
    elapsed = (time.perf_counter() - started) * 1000
    logger.info("%s %s -> %s %s (%.0f ms)", request.method, full_path, service, upstream.status_code, elapsed)
    out_headers = {k: v for k, v in upstream.headers.items() if k.lower() in FORWARD_RESPONSE_HEADERS}
    out_headers["X-Request-ID"] = request_id
    return Response(content=upstream.content, status_code=upstream.status_code, headers=out_headers)


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail}, headers={"X-Request-ID": request_id_var.get()})


@app.get("/{page:path}", include_in_schema=False)
async def static_files(page: str):
    entry = STATIC_FILES.get(page)
    if not entry:
        raise HTTPException(status_code=404, detail="Not Found")
    path = os.path.join(FRONTEND_DIR, entry[0])
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"Không tìm thấy {entry[0]}")
    return FileResponse(path, media_type=entry[1])
