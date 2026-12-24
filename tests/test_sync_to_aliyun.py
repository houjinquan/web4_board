import subprocess
from pathlib import Path

import pytest

from scripts.sync_to_aliyun import (
    auto_sync_enabled,
    code_signature,
    iter_code_relpaths,
    iter_sync_relpaths,
    market_refresh_relpaths,
    maybe_auto_sync,
    sync_code_if_changed,
    sync_directories,
    sync_relpaths,
    _run,
)


def test_sync_includes_cache_and_parquet_excludes_auth(tmp_path: Path):
    cache = tmp_path / "cache"
    parquet = tmp_path / "parquet"
    cache.mkdir()
    parquet.mkdir()
    (cache / "summary.json").write_text("{}", encoding="utf-8")
    (cache / "refresh_status.json").write_text('{"state":"running"}', encoding="utf-8")
    (parquet / "us_spx_vix.parquet").write_bytes(b"pq")
    (tmp_path / "auth.sqlite").write_bytes(b"db")
    (cache / "skip.tmp").write_text("x", encoding="utf-8")
    junk = cache / "__pycache__"
    junk.mkdir()
    (junk / "x.pyc").write_bytes(b"1")

    rels = set(iter_sync_relpaths(tmp_path))
    assert "cache/summary.json" in rels or "cache\\summary.json" in rels
    assert any(p.replace("\\", "/").endswith("us_spx_vix.parquet") for p in rels)
    assert not any("auth.sqlite" in p for p in rels)
    assert not any(p.replace("\\", "/").endswith("cache/refresh_status.json") for p in rels)
    assert not any(p.endswith(".tmp") for p in rels)
    assert not any("__pycache__" in p for p in rels)


def test_auto_sync_disabled_when_ingest_off(monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    monkeypatch.setenv("WEB4_BOARD_AUTO_SYNC", "1")
    assert auto_sync_enabled() is False


def test_maybe_auto_sync_skips_without_calling_ssh(monkeypatch, tmp_path):
    monkeypatch.setenv("WEB4_BOARD_AUTO_SYNC", "0")
    calls = []
    monkeypatch.setattr("scripts.sync_to_aliyun._run", lambda cmd: calls.append(cmd))
    result = maybe_auto_sync(tmp_path)
    assert result["skipped"] is True
    assert calls == []


def test_market_refresh_relpaths_explicit_allowlist():
    rels = market_refresh_relpaths("hk_hscei_vhscei")
    assert "parquet/hk_hscei_vhscei.parquet" in rels
    assert "cache/markets/hk_hscei_vhscei.json" in rels
    assert "cache/summary.json" in rels
    assert "cache/refresh_stamps.json" in rels
    assert "cache/refresh_last.json" in rels
    assert "parquet/cn_margin_buy_to_turnover.parquet" not in rels
    assert "parquet/brk_b.parquet" not in rels
    with_margin = market_refresh_relpaths("cn_50etf_qvix", include_margin=True)
    assert "parquet/cn_margin_buy_to_turnover.parquet" in with_margin
    with_brk = market_refresh_relpaths("us_spx_vix", include_brk=True)
    assert "parquet/brk_b.parquet" in with_brk


def test_vol_scope_refresh_relpaths_succeeded_markets_only():
    from scripts.sync_to_aliyun import vol_scope_refresh_relpaths

    rels = vol_scope_refresh_relpaths(["jp_n225_jniv", "hk_hsi_vhsi"])
    assert "parquet/jp_n225_jniv.parquet" in rels
    assert "cache/markets/hk_hsi_vhsi.json" in rels
    assert "parquet/us_spx_vix.parquet" not in rels
    assert "cache/summary.json" in rels
    assert "cache/refresh_stamps.json" in rels
    assert "cache/refresh_last.json" in rels
    assert "parquet/brk_b.parquet" not in rels


def test_vol_scope_refresh_relpaths_rates_enumerates_macro_cache(tmp_path: Path):
    from scripts.sync_to_aliyun import vol_scope_refresh_relpaths

    macro = tmp_path / "cache" / "macro"
    (macro / "families").mkdir(parents=True)
    (macro / "indicators").mkdir(parents=True)
    (macro / "summary.json").write_text("{}", encoding="utf-8")
    (macro / "families" / "rates_yields.json").write_text("{}", encoding="utf-8")
    (macro / "indicators" / "dgs10.json").write_text("{}", encoding="utf-8")
    (tmp_path / "cache" / "summary.json").write_text("{}", encoding="utf-8")

    rels = vol_scope_refresh_relpaths(
        ["us_spx_vix"],
        include_brk=True,
        include_rates=True,
        rates_raw_ids=["dgs10", "dgs2"],
        data_dir=tmp_path,
    )
    assert "parquet/brk_b.parquet" in rels
    assert "parquet/macro/raw/dgs10.parquet" in rels
    assert "parquet/macro/raw/dgs2.parquet" in rels
    assert "cache/macro/summary.json" in rels
    assert "cache/macro/families/rates_yields.json" in rels
    assert "cache/macro/indicators/dgs10.json" in rels
    assert "cache/summary.json" in rels


def test_macro_refresh_relpaths_full_excludes_vol_summary(tmp_path: Path):
    from scripts.sync_to_aliyun import macro_refresh_relpaths

    macro = tmp_path / "cache" / "macro"
    macro.mkdir(parents=True)
    (macro / "summary.json").write_text("{}", encoding="utf-8")
    (macro / "cn.json").write_text("{}", encoding="utf-8")
    (tmp_path / "cache" / "summary.json").write_text("{}", encoding="utf-8")

    rels = macro_refresh_relpaths(
        tmp_path,
        raw_ids=["cpi_u", "unrate"],
        include_cn=True,
        full_macro_cache=True,
    )
    assert "parquet/macro/raw/cpi_u.parquet" in rels
    assert "parquet/cn_macro/margin.parquet" in rels
    assert "parquet/cn_macro/ipo.parquet" in rels
    assert "parquet/cn_macro/holder.parquet" in rels
    assert "cache/macro/summary.json" in rels
    assert "cache/macro/cn.json" in rels
    assert "cache/refresh_stamps.json" in rels
    assert "cache/summary.json" not in rels
    assert "cache/refresh_last.json" not in rels


def test_macro_refresh_relpaths_labor_panels_include_both_tab_caches():
    from scripts.sync_to_aliyun import macro_refresh_relpaths

    rels = macro_refresh_relpaths(
        Path("."),
        tab="labor",
        tabs=["labor", "growth"],
        raw_ids=["payems", "gdpc1"],
        full_macro_cache=False,
    )
    assert "cache/macro/families/labor.json" in rels
    assert "cache/macro/families/growth.json" in rels
    assert "cache/macro/indicators/gdp_yoy.json" in rels
    assert "cache/macro/indicators/nfp_change.json" in rels


def test_macro_refresh_relpaths_tab_rates_scoped():
    from scripts.sync_to_aliyun import macro_refresh_relpaths

    rels = macro_refresh_relpaths(
        Path("."),
        tab="rates",
        raw_ids=["dgs10"],
        full_macro_cache=False,
    )
    assert "parquet/macro/raw/dgs10.parquet" in rels
    assert "cache/macro/summary.json" in rels
    assert "cache/refresh_stamps.json" in rels
    assert any(r.startswith("cache/macro/families/") for r in rels)
    assert any(r.startswith("cache/macro/indicators/") for r in rels)
    assert "cache/macro/cn.json" not in rels
    assert "cache/summary.json" not in rels


def test_sync_relpaths_uploads_only_listed_files(monkeypatch, tmp_path: Path):
    cache = tmp_path / "cache"
    markets = cache / "markets"
    parquet = tmp_path / "parquet"
    markets.mkdir(parents=True)
    parquet.mkdir()
    (markets / "hk_hscei_vhscei.json").write_text("{}", encoding="utf-8")
    (cache / "summary.json").write_text("{}", encoding="utf-8")
    (cache / "refresh_stamps.json").write_text("{}", encoding="utf-8")
    (cache / "refresh_last.json").write_text("{}", encoding="utf-8")
    (parquet / "hk_hscei_vhscei.parquet").write_bytes(b"pq")
    (parquet / "us_spx_vix.parquet").write_bytes(b"other")
    (cache / "macro").mkdir()
    (cache / "macro" / "cpi.json").write_text("{}", encoding="utf-8")

    calls: list[list[str]] = []
    monkeypatch.setattr("scripts.sync_to_aliyun.shutil.which", lambda _name: None)
    monkeypatch.setattr("scripts.sync_to_aliyun._run", lambda cmd, **_kw: calls.append(list(cmd)))

    sync_relpaths(
        tmp_path,
        market_refresh_relpaths("hk_hscei_vhscei"),
        "aliyun",
        "/opt/projects/web4_board",
    )

    scp = [c for c in calls if c and c[0] == "scp"]
    joined = " ".join(" ".join(c) for c in scp)
    assert "hk_hscei_vhscei.parquet" in joined
    assert "hk_hscei_vhscei.json" in joined
    assert "summary.json" in joined
    assert "us_spx_vix.parquet" not in joined
    assert "cpi.json" not in joined


def test_maybe_auto_sync_narrow_skips_code_sync(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("WEB4_BOARD_AUTO_SYNC", "1")
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "1")
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "summary.json").write_text("{}", encoding="utf-8")
    seen: dict = {}

    def fake_sync_relpaths(data_dir, relpaths, host, remote_root):
        seen["relpaths"] = list(relpaths)

    monkeypatch.setattr("scripts.sync_to_aliyun.sync_relpaths", fake_sync_relpaths)
    monkeypatch.setattr(
        "scripts.sync_to_aliyun.sync_code_if_changed",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("code sync on narrow")),
    )
    monkeypatch.setattr(
        "scripts.sync_to_aliyun.sync_directories",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("full tree on narrow")),
    )
    result = maybe_auto_sync(tmp_path, relpaths=["cache/summary.json"])
    assert result["skipped"] is False
    assert result["data_synced"] is True
    assert result.get("code_restarted") is False
    assert seen["relpaths"] == ["cache/summary.json"]


def test_code_signature_changes_with_file(tmp_path: Path):
    (tmp_path / "api").mkdir()
    target = tmp_path / "api" / "main.py"
    target.write_text("a = 1\n", encoding="utf-8")
    first = code_signature(tmp_path)
    target.write_text("a = 2\n", encoding="utf-8")
    assert code_signature(tmp_path) != first
    rels = iter_code_relpaths(tmp_path)
    assert "api/main.py" in rels or "api\\main.py" in rels


def test_sync_code_if_changed_skips_unchanged(monkeypatch, tmp_path: Path):
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "main.py").write_text("ok\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr("scripts.sync_to_aliyun._run", lambda cmd: calls.append(cmd))
    monkeypatch.setattr("scripts.sync_to_aliyun._upload_code", lambda *a, **k: calls.append("upload"))
    assert sync_code_if_changed(tmp_path, "aliyun", "/opt/projects/web4_board") is True
    assert "upload" in calls
    calls.clear()
    assert sync_code_if_changed(tmp_path, "aliyun", "/opt/projects/web4_board") is False
    assert calls == []


def test_sync_directories_uses_recursive_scp_without_rsync(monkeypatch, tmp_path: Path):
    cache = tmp_path / "cache"
    parquet = tmp_path / "parquet"
    cache.mkdir()
    parquet.mkdir()
    (cache / "summary.json").write_text("{}", encoding="utf-8")
    (cache / "refresh_status.json").write_text('{"state":"idle"}', encoding="utf-8")
    (parquet / "us_spx_vix.parquet").write_bytes(b"pq")
    calls: list[list[str]] = []
    monkeypatch.setattr("scripts.sync_to_aliyun.shutil.which", lambda _name: None)
    monkeypatch.setattr("scripts.sync_to_aliyun._run", lambda cmd, **_kw: calls.append(list(cmd)))

    sync_directories(tmp_path, "aliyun", "/opt/projects/web4_board")

    scp_calls = [c for c in calls if c and c[0] == "scp"]
    assert len(scp_calls) == 2
    assert all("-r" in c for c in scp_calls)
    assert any(str(cache) in c for c in scp_calls)
    assert any(str(parquet) in c for c in scp_calls)
    assert not any("summary.json" in part for c in scp_calls for part in c)
    prune = [c for c in calls if c[:2] == ["ssh", "aliyun"] and "refresh_status.json" in c[-1]]
    assert len(prune) == 1


def test_run_retries_then_succeeds(monkeypatch):
    attempts = {"n": 0}

    def fake_run(cmd, check=True):  # noqa: ARG001
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise subprocess.CalledProcessError(255, cmd)
        return subprocess.CompletedProcess(cmd, 0)

    sleeps: list[float] = []
    monkeypatch.setattr("scripts.sync_to_aliyun.subprocess.run", fake_run)
    monkeypatch.setattr("scripts.sync_to_aliyun.time.sleep", sleeps.append)
    _run(["scp", "a", "host:b"], retries=3)
    assert attempts["n"] == 3
    assert sleeps == [2.0, 4.0]


def test_run_raises_after_retries(monkeypatch):
    def always_fail(cmd, check=True):  # noqa: ARG001
        raise subprocess.CalledProcessError(255, cmd)

    monkeypatch.setattr("scripts.sync_to_aliyun.subprocess.run", always_fail)
    monkeypatch.setattr("scripts.sync_to_aliyun.time.sleep", lambda _s: None)
    with pytest.raises(subprocess.CalledProcessError):
        _run(["ssh", "aliyun", "true"], retries=2)


def test_code_dirs_includes_strategy():
    from scripts.sync_to_aliyun import CODE_DIRS

    assert "strategy" in CODE_DIRS
