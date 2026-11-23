import json

import pytest

from backtest.tune import TuneLockError, read_tune_status, run_tune_keep
from config import CONFIG_DIR
from storage.file_lock import RefreshLock


def _copy_groups(tmp_path):
    group_dir = tmp_path / "p_v_link"
    group_dir.mkdir()
    for name in ("index", "us_equity", "asset", "bond"):
        (group_dir / f"{name}.json").write_bytes(
            (CONFIG_DIR / "p_v_link" / f"{name}.json").read_bytes()
        )
    return group_dir


def _copy_channel_groups(tmp_path):
    for folder in ("p_v_link", "donchian", "turtle"):
        dest = tmp_path / folder
        dest.mkdir()
        for name in ("index", "us_equity", "asset", "bond"):
            (dest / f"{name}.json").write_bytes((CONFIG_DIR / folder / f"{name}.json").read_bytes())
    return dest


def _silence_keep(monkeypatch):
    monkeypatch.setattr("backtest.tune.rebuild_market_cache", lambda *_a, **_k: {"id": _a[0]})
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_market_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)


def test_keep_index_restores_options_when_rebuild_fails(tmp_path, monkeypatch):
    _copy_channel_groups(tmp_path)
    before = (tmp_path / "donchian" / "index.json").read_bytes()
    option = tmp_path / "cache" / "options" / "SPY.json"
    option.parent.mkdir(parents=True)
    option.write_text("old", encoding="utf-8")
    _silence_keep(monkeypatch)

    def boom(data_dir):
        folder = data_dir / "cache" / "options"
        (folder / "SPY.json").write_text("new", encoding="utf-8")
        (folder / "QQQ.json").write_text("new", encoding="utf-8")
        raise RuntimeError("options failed")

    monkeypatch.setattr("backtest.tune.rebuild_options_cache", boom)
    with pytest.raises(RuntimeError, match="options failed"):
        run_tune_keep(
            tmp_path, "index", {"n": 25}, config_dir=tmp_path, family="donchian", variant="mid",
        )
    assert option.read_text(encoding="utf-8") == "old"
    assert not (option.parent / "QQQ.json").exists()
    assert (tmp_path / "donchian" / "index.json").read_bytes() == before


def test_keep_donchian_writes_only_selected_variant(tmp_path, monkeypatch):
    _copy_channel_groups(tmp_path)
    pv_before = (tmp_path / "p_v_link" / "index.json").read_bytes()
    _silence_keep(monkeypatch)
    run_tune_keep(
        tmp_path, "index", {"n": 25}, config_dir=tmp_path, family="donchian", variant="mid",
    )
    raw = json.loads((tmp_path / "donchian" / "index.json").read_text(encoding="utf-8"))
    assert raw["mid"]["n"] == 25
    assert raw["long"]["n"] == 50
    assert (tmp_path / "p_v_link" / "index.json").read_bytes() == pv_before


def test_keep_equity_does_not_touch_index_and_counts_group(tmp_path, monkeypatch):
    from backtest.tune import markets_for_group

    assert [m.id for m in markets_for_group("us_equity")] == [
        "us_aapl_vxapl", "us_amzn_vxazn", "us_googl_vxgog", "us_gs_vxgs", "us_ibm_vxibm",
        "us_yinn_vhscei", "us_mstr_bitvx",
    ]
    assert len(markets_for_group("index")) == 23
    group_dir = _copy_groups(tmp_path)
    index_before = (group_dir / "index.json").read_bytes()
    seen = []

    def fake_rebuild(market_id, data_dir, settings, bind_group=True):
        seen.append((market_id, settings.p_v_link.atr_n, bind_group))
        return {"id": market_id}

    monkeypatch.setattr("backtest.tune.rebuild_market_cache", fake_rebuild)
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_market_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)
    run_tune_keep(tmp_path, "us_equity", {"atr_n": 30}, config_dir=tmp_path)
    assert [row[0] for row in seen] == [m.id for m in markets_for_group("us_equity")]
    assert seen[0][1] == 30 and seen[0][2] is False
    written = json.loads((group_dir / "us_equity.json").read_text(encoding="utf-8"))
    assert written["atr_n"] == 30
    assert (group_dir / "index.json").read_bytes() == index_before
    assert read_tune_status(tmp_path)["state"] == "done"
    assert read_tune_status(tmp_path)["progress"] == {"done": 7, "total": 7}


def test_keep_leaves_file_when_rebuild_fails(tmp_path, monkeypatch):
    group_dir = _copy_groups(tmp_path)
    before = (group_dir / "us_equity.json").read_bytes()
    calls = {"n": 0}

    def fake_rebuild(market_id, data_dir, settings, bind_group=True):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("rebuild failed")
        return {"id": market_id}

    monkeypatch.setattr("backtest.tune.rebuild_market_cache", fake_rebuild)
    with pytest.raises(RuntimeError, match="rebuild failed"):
        run_tune_keep(tmp_path, "us_equity", {"atr_n": 30}, config_dir=tmp_path)
    assert (group_dir / "us_equity.json").read_bytes() == before
    assert read_tune_status(tmp_path)["state"] == "failed"


def test_keep_restores_cache_when_write_fails(tmp_path, monkeypatch):
    group_dir = _copy_groups(tmp_path)
    equity_before = (group_dir / "us_equity.json").read_bytes()
    cache_dir = tmp_path / "cache" / "markets"
    cache_dir.mkdir(parents=True)
    first_path = cache_dir / "us_aapl_vxapl.json"
    first_path.write_text('{"id": "old"}\n', encoding="utf-8")
    first_before = first_path.read_bytes()
    calls = {"n": 0}

    def fake_write(data_dir, payload):
        calls["n"] += 1
        path = data_dir / "cache" / "markets" / f"{payload['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
        if calls["n"] == 2:
            raise RuntimeError("write failed")

    monkeypatch.setattr("backtest.tune.rebuild_market_cache", lambda market_id, *_a, **_k: {"id": market_id})
    monkeypatch.setattr("backtest.tune.write_market_cache", fake_write)
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)
    with pytest.raises(RuntimeError, match="write failed"):
        run_tune_keep(tmp_path, "us_equity", {"atr_n": 30}, config_dir=tmp_path)
    assert (group_dir / "us_equity.json").read_bytes() == equity_before
    assert first_path.read_bytes() == first_before
    assert read_tune_status(tmp_path)["state"] == "failed"


def test_keep_refuses_when_refresh_lock_held(tmp_path):
    group_dir = _copy_groups(tmp_path)
    before = (group_dir / "us_equity.json").read_bytes()
    lock = RefreshLock(tmp_path / ".refresh.lock")
    assert lock.acquire()
    try:
        with pytest.raises(TuneLockError):
            run_tune_keep(tmp_path, "us_equity", {"atr_n": 30}, config_dir=tmp_path)
        assert (group_dir / "us_equity.json").read_bytes() == before
    finally:
        lock.release()
