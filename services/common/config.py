import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
load_dotenv(os.path.join(ROOT_DIR, ".env"))

APP_ENV = os.getenv("APP_ENV", "local")
DATA_DIR = os.getenv("DATA_DIR", os.path.join(ROOT_DIR, "data"))
SCHEMA_DIR = os.getenv("SCHEMA_DIR", os.path.join(ROOT_DIR, "database"))
FRONTEND_DIR = os.getenv("FRONTEND_DIR", os.path.join(ROOT_DIR, "frontend"))
KEYS_DIR = os.getenv("KEYS_DIR", os.path.join(ROOT_DIR, "keys"))

USER_SERVICE_URL = os.getenv("USER_SERVICE_URL", "http://127.0.0.1:8001")
WALLET_SERVICE_URL = os.getenv("WALLET_SERVICE_URL", "http://127.0.0.1:8002")
NOTIFICATION_SERVICE_URL = os.getenv("NOTIFICATION_SERVICE_URL", "http://127.0.0.1:8003")
TRANSFER_SERVICE_URL = os.getenv("TRANSFER_SERVICE_URL", "http://127.0.0.1:8004")
EMAIL_PROVIDER_URL = os.getenv("EMAIL_PROVIDER_URL", "http://127.0.0.1:9000")

PUBLIC_GATEWAY_URL = os.getenv("PUBLIC_GATEWAY_URL", "http://localhost:8000")
PUBLIC_WS_URL = os.getenv("PUBLIC_WS_URL", "ws://localhost:8003/ws/notifications")
PUBLIC_MAIL_URL = os.getenv("PUBLIC_MAIL_URL", "http://localhost:9000/inbox")

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "dev-internal-key-change-me")
EMAIL_API_KEY = os.getenv("EMAIL_API_KEY", "demo-secret-key")
NOTIFICATION_WEBHOOK_URL = os.getenv(
    "NOTIFICATION_WEBHOOK_URL", f"{NOTIFICATION_SERVICE_URL}/webhooks/email-status"
)

ALGORITHM = "RS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
PRIVATE_KEY_PATH = os.getenv("JWT_PRIVATE_KEY_PATH", os.path.join(KEYS_DIR, "private_key.pem"))
PUBLIC_KEY_PATH = os.getenv("JWT_PUBLIC_KEY_PATH", os.path.join(KEYS_DIR, "public_key.pem"))

OTP_TTL_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
WELCOME_BALANCE = 1_000_000
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "5.0"))
SHOW_DEMO_OTP = os.getenv("SHOW_DEMO_OTP", "false").strip().lower() == "true"
RECONCILE_INTERVAL_SECONDS = int(os.getenv("RECONCILE_INTERVAL_SECONDS", "30"))

VN_TZ = timezone(timedelta(hours=7))


def now_text(offset_minutes: int = 0) -> str:
    moment = datetime.now(VN_TZ) + timedelta(minutes=offset_minutes)
    return moment.strftime("%Y-%m-%d %H:%M:%S")
