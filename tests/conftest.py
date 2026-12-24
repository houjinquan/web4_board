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


@pytest.fixture(autouse=True)
def _no_brk_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """刷新测试不打 Yahoo。需要真拉数的测试自行覆盖。"""
    import api.refresh_service as refresh_service

    monkeypatch.setattr(refresh_service, "refresh_brk_price", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        refresh_service, "refresh_inverse_etfs_for_markets", lambda *args, **kwargs: []
    )
