"""鉴权与运行开关：JWT、管理员、是否允许 ingest。"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.user_store import get_user_by_id, init_db, promote_admin_email

bearer_scheme = HTTPBearer(auto_error=False)
JWT_ALG = "HS256"
TOKEN_DAYS = 7


def jwt_secret() -> str:
    """签发/校验 JWT 的密钥，未配置则拒绝启动鉴权相关逻辑。"""
    secret = os.environ.get("WEB4_BOARD_JWT_SECRET", "")
    if not secret:
        raise RuntimeError("WEB4_BOARD_JWT_SECRET is required")
    return secret


def admin_email() -> str:
    """环境变量中的管理员邮箱；注册时匹配则升为 admin。"""
    return os.environ.get("WEB4_BOARD_ADMIN_EMAIL", "").strip().lower()


def expose_reset_token() -> bool:
    """本地调试：忘记密码接口直接把重置令牌返回给前端。"""
    return os.environ.get("WEB4_BOARD_EXPOSE_RESET_TOKEN", "") == "1"


def ingest_enabled() -> bool:
    """是否打外网。阿里云必须为 0，只按 parquet 重建 cache。"""
    from api.refresh_mode import ingest_enabled as _ingest_enabled

    return _ingest_enabled()


def data_dir_of(request: Request) -> Path:
    if hasattr(request.app.state, "data_dir"):
        return Path(request.app.state.data_dir)
    from config import PROJECT_ROOT

    return PROJECT_ROOT / "data"


def bootstrap_auth(data_dir: Path) -> None:
    """启动时建用户表，并把配置的管理员邮箱提升为 admin。"""
    init_db(data_dir)
    promote_admin_email(data_dir, admin_email())


def hash_password(password: str) -> str:
    """bcrypt 哈希，写入 users.password_hash。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文密码；哈希损坏时返回 False 而不是抛错。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: dict) -> str:
    """签发 7 天 JWT，payload 含用户 id / email / role。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user["id"]),
        "email": user["email"],
        "role": user["role"],
        "iat": int(now.timestamp()),
        "exp": now + timedelta(days=TOKEN_DAYS),
    }
    return jwt.encode(payload, jwt_secret(), algorithm=JWT_ALG)


def public_user(user: dict) -> dict:
    """返回给前端的用户字段，不含密码哈希。"""
    return {
        "email": user["email"],
        "role": user["role"],
        "email_verified": bool(user["email_verified"]),
    }


def token_response(user: dict) -> dict:
    return {"token": create_access_token(user), "user": public_user(user)}


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """从 Bearer JWT 解析当前用户；无效令牌返回 401。"""
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(creds.credentials, jwt_secret(), algorithms=[JWT_ALG])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = get_user_by_id(data_dir_of(request), user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def verify_admin(user: dict = Depends(get_current_user)) -> dict:
    """刷新等写操作依赖：非 admin 返回 403。"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return user
