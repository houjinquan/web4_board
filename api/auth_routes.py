"""注册、登录、忘记/重置密码。"""

from __future__ import annotations

import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, status

from api.auth import (
    admin_email,
    create_access_token,
    data_dir_of,
    expose_reset_token,
    get_current_user,
    hash_password,
    public_user,
    token_response,
    verify_password,
)
from api.schemas import (
    AuthTokenResponse,
    EmailPasswordIn,
    ForgotRequest,
    ForgotResponse,
    ResetPasswordIn,
    UserPublic,
)
from api.user_store import (
    consume_reset_token,
    create_user,
    get_user_by_email,
    set_password_hash,
    store_reset_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: EmailPasswordIn, request: Request) -> AuthTokenResponse:
    """邮箱注册。邮箱等于 WEB4_BOARD_ADMIN_EMAIL 时角色为 admin。"""
    data_dir = data_dir_of(request)
    if get_user_by_email(data_dir, body.email) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="邮箱已注册")
    role = "admin" if body.email == admin_email() else "user"
    try:
        user = create_user(data_dir, body.email, hash_password(body.password), role)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="邮箱已注册")
    return AuthTokenResponse(**token_response(user))


@router.post("/login", response_model=AuthTokenResponse)
def login(body: EmailPasswordIn, request: Request) -> AuthTokenResponse:
    """邮箱 + 密码登录，返回 JWT。"""
    data_dir = data_dir_of(request)
    user = get_user_by_email(data_dir, body.email)
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )
    return AuthTokenResponse(
        token=create_access_token(user),
        user=UserPublic(**public_user(user)),
    )


@router.get("/me", response_model=UserPublic)
def me(user: dict = Depends(get_current_user)) -> UserPublic:
    """用当前 JWT 恢复会话。"""
    return UserPublic(**public_user(user))


@router.post("/forgot", response_model=ForgotResponse, response_model_exclude_none=True)
def forgot(body: ForgotRequest, request: Request) -> ForgotResponse:
    """生成重置令牌。默认不回传；本地可设 EXPOSE_RESET_TOKEN=1。"""
    data_dir = data_dir_of(request)
    user = get_user_by_email(data_dir, body.email)
    reset_token: str | None = None
    if user is not None:
        reset_token = secrets.token_urlsafe(32)
        store_reset_token(data_dir, user["id"], reset_token)
        if not expose_reset_token():
            reset_token = None
    return ForgotResponse(ok=True, reset_token=reset_token)


@router.post("/reset")
def reset_password(body: ResetPasswordIn, request: Request) -> dict:
    """消耗一次性令牌后改密。"""
    data_dir = data_dir_of(request)
    user = consume_reset_token(data_dir, body.email, body.token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")
    set_password_hash(data_dir, user["email"], hash_password(body.password))
    return {"ok": True}
