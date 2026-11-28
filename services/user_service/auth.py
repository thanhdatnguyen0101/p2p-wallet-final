from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

from jose import jwt
from pwdlib import PasswordHash

from ..common.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, PRIVATE_KEY_PATH

pwd_context = PasswordHash.recommended()


@lru_cache
def private_key() -> str:
    with open(PRIVATE_KEY_PATH, "r", encoding="utf-8") as f:
        return f.read()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    return jwt.encode(to_encode, private_key(), algorithm=ALGORITHM)


def token_for_user(user: dict) -> str:
    return create_access_token(
        data={
            "sub": str(user["id"]),
            "username": user["username"],
            "email": user["email"],
            "role": user["role"],
        },
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
