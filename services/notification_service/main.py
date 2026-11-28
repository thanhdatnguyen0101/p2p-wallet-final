from ..common.app import create_app
from ..common.logging_utils import setup_logging
from .router import router, ws_router
from .utils import db

logger = setup_logging("notification-service")

app = create_app(
    title="Notification Service",
    description="Sinh/xác thực OTP (băm SHA-256, tối đa 5 lần nhập sai), gửi email qua nhà cung cấp bên thứ ba, nhận webhook trạng thái, đẩy thông báo realtime qua WebSocket.",
    logger=logger,
    routers=[router],
    ws_routers=[ws_router],
    on_startup=db.ensure_schema,
)
