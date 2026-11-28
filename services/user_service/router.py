import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Path, status
from fastapi.concurrency import run_in_threadpool
from fastapi.security import OAuth2PasswordRequestForm

from ..common.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    NOTIFICATION_SERVICE_URL,
    TRANSFER_SERVICE_URL,
    WALLET_SERVICE_URL,
    WELCOME_BALANCE,
)
from ..common.http_client import call_service
from ..common.security import CurrentUser, get_current_admin_user, get_current_user, require_internal
from . import database as repo
from .auth import token_for_user, verify_password
from .model import (
    AdminUserCreate,
    AdminUserUpdate,
    ForgotPasswordRequest,
    Message,
    ResetPasswordRequest,
    Token,
    User,
    UserBatchRequest,
    UserBatchResponse,
    UserCreate,
)

logger = logging.getLogger("user-service")
router = APIRouter()


async def create_user_with_wallet(payload: UserCreate, balance: int) -> dict:
    user = await run_in_threadpool(
        repo.insert_user, payload.username, payload.email, payload.full_name, payload.password
    )
    status_code, data = await call_service(
        "POST",
        f"{WALLET_SERVICE_URL}/api/internal/wallets",
        json={"user_id": user["id"], "initial_balance": balance},
        internal=True,
    )
    if status_code != 201:
        await run_in_threadpool(repo.delete_user_row, user["id"])
        logger.warning("Bù trừ: xoá user #%s vì tạo ví thất bại (%s)", user["id"], status_code)
        raise HTTPException(status_code=503, detail="Không tạo được ví nên đã huỷ tạo tài khoản")
    logger.info("Tạo user #%s kèm ví #%s", user["id"], data.get("id"))
    return user


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "user-service", "status": "ok"}


@router.post("/api/auth/token", response_model=Token, tags=["Auth"])
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = repo.get_user_by_username(form_data.username)
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user["disabled"]:
        raise HTTPException(status_code=400, detail="Inactive user")
    logger.info("User %s đăng nhập", user["username"])
    return {"access_token": token_for_user(user), "token_type": "bearer", "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60}


@router.post("/api/auth/register", status_code=201, response_model=User, tags=["Auth"])
async def register(payload: UserCreate):
    return await create_user_with_wallet(payload, WELCOME_BALANCE)


@router.get("/api/users/me", response_model=User, tags=["Users"])
def read_users_me(current: CurrentUser = Depends(get_current_user)):
    user = repo.get_user(current.id)
    if not user:
        raise HTTPException(status_code=404, detail="Người dùng không tồn tại")
    if user["disabled"]:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


@router.post("/api/auth/forgot-password", response_model=Message, tags=["Quên mật khẩu"])
async def forgot_password(payload: ForgotPasswordRequest):
    user = await run_in_threadpool(repo.get_user_by_email, payload.email)
    if user and not user["disabled"]:
        status_code, data = await call_service(
            "POST",
            f"{NOTIFICATION_SERVICE_URL}/api/internal/otp/generate",
            json={"purpose": "FORGOT_PASSWORD", "email": user["email"]},
            internal=True,
        )
        if status_code != 201:
            raise HTTPException(status_code=503, detail=data.get("error", "Không thể gửi mã OTP lúc này"))
    return {"message": "Nếu email tồn tại trong hệ thống, mã OTP đã được gửi tới email đó."}


@router.post("/api/auth/reset-password", response_model=Message, tags=["Quên mật khẩu"])
async def reset_password(payload: ResetPasswordRequest):
    status_code, data = await call_service(
        "POST",
        f"{NOTIFICATION_SERVICE_URL}/api/internal/otp/verify",
        json={"purpose": "FORGOT_PASSWORD", "email": payload.email, "code": payload.otp_code},
        internal=True,
    )
    if status_code != 200:
        raise HTTPException(status_code=status_code, detail=data.get("error", "Mã OTP không hợp lệ"))
    await run_in_threadpool(repo.set_password_by_email, payload.email, payload.new_password)
    return {"message": "Đặt lại mật khẩu thành công, vui lòng đăng nhập lại."}


@router.get("/api/admin/users", response_model=List[User], tags=["Admin"])
def admin_list_users(admin: CurrentUser = Depends(get_current_admin_user)):
    return repo.list_users()


@router.post("/api/admin/users", status_code=201, response_model=User, tags=["Admin"])
async def admin_create_user(payload: AdminUserCreate, admin: CurrentUser = Depends(get_current_admin_user)):
    return await create_user_with_wallet(payload, payload.initial_balance)


@router.put("/api/admin/users/{user_id}", response_model=User, tags=["Admin"])
def admin_update_user(
    payload: AdminUserUpdate,
    user_id: int = Path(..., gt=0),
    admin: CurrentUser = Depends(get_current_admin_user),
):
    if user_id == admin.id and payload.disabled:
        raise HTTPException(status_code=400, detail="Không thể tự khoá tài khoản quản trị đang đăng nhập")
    return repo.update_user(user_id, payload.model_dump(exclude_none=True))


@router.delete("/api/admin/users/{user_id}", response_model=Message, tags=["Admin"])
async def admin_delete_user(user_id: int = Path(..., gt=0), admin: CurrentUser = Depends(get_current_admin_user)):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Không thể tự xoá tài khoản quản trị đang đăng nhập")
    user = await run_in_threadpool(repo.get_user, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Người dùng không tồn tại")
    w_status, wallet = await call_service("GET", f"{WALLET_SERVICE_URL}/api/internal/wallets/by-user/{user_id}", internal=True)
    if w_status not in (200, 404):
        raise HTTPException(status_code=503, detail=wallet.get("error", "Wallet Service không phản hồi"))
    if w_status == 200:
        t_status, stats = await call_service(
            "GET", f"{TRANSFER_SERVICE_URL}/api/internal/transactions/count?wallet_id={wallet['id']}", internal=True
        )
        if t_status != 200:
            raise HTTPException(status_code=503, detail=stats.get("error", "Transfer Service không phản hồi"))
        if stats["count"] > 0:
            raise HTTPException(status_code=409, detail="Không thể xoá: người dùng đã có lịch sử giao dịch")
        d_status, deleted = await call_service(
            "DELETE", f"{WALLET_SERVICE_URL}/api/internal/wallets/by-user/{user_id}", internal=True
        )
        if d_status not in (200, 404):
            raise HTTPException(status_code=d_status, detail=deleted.get("error", "Không xoá được ví"))
    await run_in_threadpool(repo.delete_user_row, user_id)
    logger.info("Admin %s xoá user #%s", admin.username, user_id)
    return {"message": "Đã xoá người dùng"}


@router.post(
    "/api/internal/users/batch",
    response_model=UserBatchResponse,
    tags=["Nội bộ"],
    dependencies=[Depends(require_internal)],
)
def internal_users_batch(payload: UserBatchRequest):
    return {"users": repo.users_by_ids(sorted(set(payload.ids)))}
