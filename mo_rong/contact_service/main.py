from services.common.app import create_app
from services.common.logging_utils import setup_logging
from .database import db
from .router import router

logger = setup_logging("contact-service")

app = create_app(
    title="Contact Service (mở rộng)",
    description="Danh bạ người nhận: lưu ví hay chuyển tiền kèm biệt danh. CSDL riêng, xác thực JWT bằng public key, kiểm tra ví qua Wallet Service.",
    logger=logger,
    routers=[router],
    on_startup=db.ensure_schema,
)
