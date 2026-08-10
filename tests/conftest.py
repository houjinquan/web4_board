from pathlib import Path

from config import PROJECT_ROOT

import pytest


@pytest.fixture
def project_root() -> Path:
    return PROJECT_ROOT
