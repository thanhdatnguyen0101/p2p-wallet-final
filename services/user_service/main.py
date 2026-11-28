from ..common.app import create_app
from ..common.logging_utils import setup_logging
from .database import init_db
from .router import router

logger = setup_logging("user-service")

app = create_app(
    title="User Service (Auth)",
    description="Đăng ký, cấp JWT RS256 (khoá riêng chỉ nằm ở service này), quên mật khẩu, quản trị người dùng.",
    logger=logger,
    routers=[router],
    on_startup=init_db,
)
