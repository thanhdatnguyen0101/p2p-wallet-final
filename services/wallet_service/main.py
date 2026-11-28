from ..common.app import create_app
from ..common.logging_utils import setup_logging
from .database import db
from .router import router

logger = setup_logging("wallet-service")

app = create_app(
    title="Wallet Service",
    description="Quản lý số dư ví và Sổ cái kép DEBIT/CREDIT. Xác thực JWT bằng public key (RS256).",
    logger=logger,
    routers=[router],
    on_startup=db.ensure_schema,
)
