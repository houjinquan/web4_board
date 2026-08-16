"""用户与密码重置令牌，落在 data/auth.sqlite。"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    email_verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT NULL
);
"""


def db_path(data_dir: Path) -> Path:
    """用户库路径；目录不存在则创建。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "auth.sqlite"


def connect(data_dir: Path) -> sqlite3.Connection:
    """打开 SQLite 并确保表结构存在。"""
    conn = sqlite3.connect(db_path(data_dir))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def init_db(data_dir: Path) -> None:
    """幂等建表。"""
    with connect(data_dir) as conn:
        conn.executescript(SCHEMA)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "email": str(row["email"]),
        "password_hash": str(row["password_hash"]),
        "role": str(row["role"]),
        "email_verified": bool(row["email_verified"]),
        "created_at": str(row["created_at"]),
    }


def get_user_by_email(data_dir: Path, email: str) -> dict[str, Any] | None:
    """按小写邮箱查用户。"""
    with connect(data_dir) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
    return _row_user(row) if row else None


def get_user_by_id(data_dir: Path, user_id: int) -> dict[str, Any] | None:
    """按主键查用户（JWT sub）。"""
    with connect(data_dir) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_user(row) if row else None


def create_user(
    data_dir: Path,
    email: str,
    password_hash: str,
    role: str,
) -> dict[str, Any]:
    """插入用户。邮箱冲突由调用方捕获 IntegrityError。"""
    email = email.strip().lower()
    with connect(data_dir) as conn:
        cur = conn.execute(
            """
            INSERT INTO users (email, password_hash, role, email_verified, created_at)
            VALUES (?, ?, ?, 0, ?)
            """,
            (email, password_hash, role, _iso(_now())),
        )
        user_id = int(cur.lastrowid)
    user = get_user_by_id(data_dir, user_id)
    assert user is not None
    return user


def set_password_hash(data_dir: Path, email: str, password_hash: str) -> bool:
    """改密。用户不存在返回 False。"""
    with connect(data_dir) as conn:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? WHERE email = ?",
            (password_hash, email.strip().lower()),
        )
        return cur.rowcount > 0


def promote_admin_email(data_dir: Path, admin_email: str) -> None:
    """启动时把配置邮箱的角色写成 admin。"""
    email = admin_email.strip().lower()
    if not email:
        return
    with connect(data_dir) as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE email = ?", (email,))


def hash_reset_token(token: str) -> str:
    """重置令牌只存 SHA-256，明文仅返回给调用方。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def invalidate_unused_tokens(data_dir: Path, user_id: int) -> None:
    """作废该用户尚未使用的重置令牌。"""
    with connect(data_dir) as conn:
        conn.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = ?
            WHERE user_id = ? AND used_at IS NULL
            """,
            (_iso(_now()), user_id),
        )


def store_reset_token(data_dir: Path, user_id: int, token: str, ttl_hours: int = 1) -> None:
    """写入新令牌（默认 1 小时有效），并作废旧令牌。"""
    invalidate_unused_tokens(data_dir, user_id)
    expires = _now() + timedelta(hours=ttl_hours)
    with connect(data_dir) as conn:
        conn.execute(
            """
            INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, used_at)
            VALUES (?, ?, ?, NULL)
            """,
            (user_id, hash_reset_token(token), _iso(expires)),
        )


def consume_reset_token(data_dir: Path, email: str, token: str) -> dict[str, Any] | None:
    """校验并一次性消耗令牌；失败返回 None。"""
    user = get_user_by_email(data_dir, email)
    if user is None:
        return None
    token_hash = hash_reset_token(token)
    now = _now()
    with connect(data_dir) as conn:
        row = conn.execute(
            """
            SELECT * FROM password_reset_tokens
            WHERE user_id = ? AND token_hash = ? AND used_at IS NULL
            ORDER BY id DESC LIMIT 1
            """,
            (user["id"], token_hash),
        ).fetchone()
        if row is None:
            return None
        expires = datetime.strptime(str(row["expires_at"]), "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        if expires < now:
            return None
        conn.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE id = ?",
            (_iso(now), int(row["id"])),
        )
    return user
