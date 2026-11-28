import secrets
from functools import lru_cache
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from .config import ALGORITHM, INTERNAL_API_KEY, PUBLIC_GATEWAY_URL, PUBLIC_KEY_PATH

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{PUBLIC_GATEWAY_URL}/api/auth/token", auto_error=False)


class CurrentUser(BaseModel):
    id: int
    username: str
    email: str
    role: str
    token: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@lru_cache
def public_key() -> str:
    with open(PUBLIC_KEY_PATH, "r", encoding="utf-8") as f:
        return f.read()


def credentials_exception(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_token(token: str) -> CurrentUser:
    try:
        payload = jwt.decode(token, public_key(), algorithms=[ALGORITHM])
    except JWTError:
        raise credentials_exception()
    sub = payload.get("sub")
    if sub is None:
        raise credentials_exception()
    return CurrentUser(
        id=int(sub),
        username=payload.get("username", ""),
        email=payload.get("email", ""),
        role=payload.get("role", "user"),
        token=token,
    )


async def get_current_user(token: Optional[str] = Depends(oauth2_scheme)) -> CurrentUser:
    if not token:
        raise credentials_exception("Not authenticated")
    return decode_token(token)


async def get_current_admin_user(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    return user


def is_internal_key(key: Optional[str]) -> bool:
    return bool(key) and secrets.compare_digest(key, INTERNAL_API_KEY)


async def require_internal(x_api_key: Optional[str] = Header(None)) -> None:
    if not is_internal_key(x_api_key):
        raise HTTPException(status_code=403, detail="API nội bộ, chỉ các service trong hệ thống được gọi")


async def get_caller(
    x_api_key: Optional[str] = Header(None),
    token: Optional[str] = Depends(oauth2_scheme),
) -> Optional[CurrentUser]:
    if is_internal_key(x_api_key):
        return None
    if not token:
        raise credentials_exception("Not authenticated")
    return decode_token(token)
