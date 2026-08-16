from pathlib import Path

import pytest

from config import PROJECT_ROOT


@pytest.fixture
def project_root() -> Path:
    """测试用项目根目录。"""
    return PROJECT_ROOT


@pytest.fixture(autouse=True)
def _jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """每个测试注入 JWT 密钥，并关闭自动 scp。"""
    monkeypatch.setenv("WEB4_BOARD_JWT_SECRET", "test-secret-not-for-prod-use-32b!")
    monkeypatch.setenv("WEB4_BOARD_AUTO_SYNC", "0")
