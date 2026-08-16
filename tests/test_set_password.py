from pathlib import Path

from api.auth import hash_password, verify_password
from api.user_store import create_user, get_user_by_email, init_db
from scripts.set_password import set_password


def test_set_password_updates_hash(tmp_path: Path):
    init_db(tmp_path)
    create_user(tmp_path, "a@b.com", hash_password("password1"), "user")
    set_password(tmp_path, "a@b.com", "newpass12")
    user = get_user_by_email(tmp_path, "a@b.com")
    assert user is not None
    assert verify_password("newpass12", user["password_hash"])
    assert not verify_password("password1", user["password_hash"])
