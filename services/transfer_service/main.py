import asyncio

from ..common.app import create_app
from ..common.config import RECONCILE_INTERVAL_SECONDS
from ..common.logging_utils import setup_logging
from .router import reconcile_once, router
from .utils import db

logger = setup_logging("transfer-service")
background = {}


async def reconcile_loop() -> None:
    while True:
        try:
            report = await reconcile_once()
            if any(report.values()):
                logger.info("Đối soát định kỳ: %s", report)
        except Exception as exc:
            logger.warning("Đối soát lỗi: %s", exc)
        await asyncio.sleep(RECONCILE_INTERVAL_SECONDS)


async def startup() -> None:
    db.ensure_schema()
    background["reconcile"] = asyncio.create_task(reconcile_loop())


async def shutdown() -> None:
    task = background.pop("reconcile", None)
    if task:
        task.cancel()


app = create_app(
    title="Transfer Service (Orchestrator)",
    description="Điều phối chuyển tiền 2 bước có OTP, Idempotency-Key chống gửi trùng, khoá trạng thái chống xác nhận đồng thời, đối soát định kỳ.",
    logger=logger,
    routers=[router],
    on_startup=startup,
    on_shutdown=shutdown,
)
