import logging
from typing import Callable, List, Optional

from fastapi import APIRouter, Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .http_client import close_client
from .logging_utils import make_request_context, request_id_var


def create_app(
    title: str,
    description: str,
    logger: logging.Logger,
    routers: List[APIRouter],
    ws_routers: Optional[List[APIRouter]] = None,
    on_startup: Optional[Callable] = None,
    on_shutdown: Optional[Callable] = None,
) -> FastAPI:
    app = FastAPI(title=title, description=description, version="3.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    @app.on_event("startup")
    async def startup():
        logger.info("%s đang khởi động", title)
        if on_startup:
            result = on_startup()
            if hasattr(result, "__await__"):
                await result

    @app.on_event("shutdown")
    async def shutdown():
        if on_shutdown:
            result = on_shutdown()
            if hasattr(result, "__await__"):
                await result
        await close_client()
        logger.info("%s đã dừng", title)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request, exc):
        if exc.status_code >= 500:
            logger.warning("HTTP %s: %s", exc.status_code, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.detail},
            headers={**(getattr(exc, "headers", None) or {}), "X-Request-ID": request_id_var.get()},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request, exc):
        details = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path", "header")]
            message = err.get("msg", "")
            if message.startswith("Value error, "):
                message = message[len("Value error, "):]
            details.append({"field": ".".join(loc) or "body", "message": message})
        summary = "; ".join(
            d["message"] if d["field"] == "body" else f"{d['field']}: {d['message']}" for d in details
        ) or "Dữ liệu không hợp lệ"
        return JSONResponse(
            status_code=422,
            content={"error": f"Dữ liệu không hợp lệ - {summary}", "details": details},
            headers={"X-Request-ID": request_id_var.get()},
        )

    context = make_request_context(logger)
    for router in routers:
        app.include_router(router, dependencies=[Depends(context)])
    for router in ws_routers or []:
        app.include_router(router)
    return app
