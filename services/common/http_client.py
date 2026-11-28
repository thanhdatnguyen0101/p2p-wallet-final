from typing import Any, Dict, Optional, Tuple

import httpx

from .config import HTTP_TIMEOUT, INTERNAL_API_KEY
from .logging_utils import request_id_var

_client: Optional[httpx.AsyncClient] = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def call_service(
    method: str,
    url: str,
    *,
    json: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
    internal: bool = False,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[int, Dict[str, Any]]:
    send_headers = {"X-Request-ID": request_id_var.get()}
    if token:
        send_headers["Authorization"] = f"Bearer {token}"
    if internal:
        send_headers["X-API-Key"] = INTERNAL_API_KEY
    if headers:
        send_headers.update(headers)
    try:
        res = await get_client().request(method, url, json=json, headers=send_headers)
    except httpx.RequestError:
        service = url.split("/api")[0].split("/webhooks")[0]
        return 503, {"error": f"Không thể kết nối tới dịch vụ {service}"}
    try:
        data = res.json()
    except ValueError:
        data = {"error": res.text}
    if not isinstance(data, dict):
        data = {"data": data}
    return res.status_code, data
