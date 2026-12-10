"""RefreshMode: Ingest vs Rebuild, from deploy env."""

from __future__ import annotations

import os


def ingest_enabled() -> bool:
    """True = **Ingest** (may hit the network); False = **Rebuild** only.

    Aliyun must set ``WEB4_BOARD_REFRESH_INGEST=0``.
    """
    return os.environ.get("WEB4_BOARD_REFRESH_INGEST", "1") != "0"
