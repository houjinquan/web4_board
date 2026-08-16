"""应急改密：直接写 SQLite，不发邮件。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from api.auth import hash_password
from api.user_store import init_db, set_password_hash
from config import PROJECT_ROOT


def set_password(data_dir: Path, email: str, password: str) -> None:
    """用户不存在则退出码非 0。"""
    if len(password) < 8:
        raise SystemExit("password must be at least 8 characters")
    init_db(data_dir)
    if not set_password_hash(data_dir, email, hash_password(password)):
        raise SystemExit(f"user not found: {email}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Reset a web4_board user password.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--data-dir", default=str(PROJECT_ROOT / "data"))
    args = parser.parse_args(argv)
    set_password(Path(args.data_dir), args.email, args.password)
    print("password updated")


if __name__ == "__main__":
    main(sys.argv[1:])
