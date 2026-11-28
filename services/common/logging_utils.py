import logging
import sys
import uuid
from contextvars import ContextVar
from typing import Optional

from fastapi import Header, Request, Response

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


def setup_logging(service_name: str) -> logging.Logger:
    logger = logging.getLogger(service_name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(
            logging.Formatter(f"%(asctime)s %(levelname)s [{service_name}] [req=%(request_id)s] %(message)s")
        )
        handler.addFilter(RequestIdFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def make_request_context(logger: logging.Logger):
    async def request_context(
        request: Request,
        response: Response,
        x_request_id: Optional[str] = Header(None, description="Mã truy vết yêu cầu, Gateway tự sinh nếu thiếu"),
    ) -> str:
        rid = x_request_id or uuid.uuid4().hex
        request_id_var.set(rid)
        response.headers["X-Request-ID"] = rid
        logger.info("%s %s", request.method, request.url.path)
        return rid

    return request_context
