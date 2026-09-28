# -*- coding: utf-8 -*-
"""TDD: options_cache_rebuild CLI –- full mode skips Yahoo; incremental passes new_dates."""
from __future__ import annotations

import pandas as pd
import pytest

from jobs.options_cache_rebuild import main


# ---------------------------------------------------------------------------
# Shared mocks
# ---------------------------------------------------------------------------

def _noop_write_cache(*a, **k):
    return {"missing": [], "as_of": None, "generated_at_bj": ""}


def _noop_apply_signal(ticker, new_dates, option_root, settings=None):
    return []


# ---------------------------------------------------------------------------
# full mode
# ---------------------------------------------------------------------------

def test_full_mode_does_not_fetch_yahoo(tmp_path, monkeypatch):
    """--mode full must NEVER call fetch_yahoo_ohlc."""
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.fetch_yahoo_ohlc",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("yahoo should not be called")),
    )
    seen: dict = {}
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.apply_signal_update",
        lambda ticker, new_dates, option_root, settings=None: seen.update(new_dates=new_dates) or [],
    )
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.write_options_cache",
        _noop_write_cache,
    )

    rc = main([
        "--ticker", "USAR",
        "--option-root", str(tmp_path),
        "--data-dir", str(tmp_path / "board"),
    ])
    assert rc == 0
    assert seen.get("new_dates") is None, f"full mode must pass new_dates=None, got: {seen}"


def test_full_mode_default_when_no_mode_flag(tmp_path, monkeypatch):
    """Omitting --mode should default to full (new_dates=None)."""
    seen: dict = {}
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.fetch_yahoo_ohlc",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("yahoo called")),
    )
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.apply_signal_update",
        lambda ticker, new_dates, option_root, settings=None: seen.update(new_dates=new_dates) or [],
    )
    monkeypatch.setattr("jobs.options_cache_rebuild.write_options_cache", _noop_write_cache)

    main(["--ticker", "USAR", "--option-root", str(tmp_path), "--data-dir", str(tmp_path / "board")])
    assert seen.get("new_dates") is None


# ---------------------------------------------------------------------------
# incremental mode
# ---------------------------------------------------------------------------

def test_incremental_mode_passes_dates(tmp_path, monkeypatch):
    """--mode incremental --new-date DATE should call apply_signal_update with that date list."""
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.fetch_yahoo_ohlc",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("yahoo called")),
    )
    seen: dict = {}
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.apply_signal_update",
        lambda ticker, new_dates, option_root, settings=None: seen.update(new_dates=new_dates) or [],
    )
    monkeypatch.setattr("jobs.options_cache_rebuild.write_options_cache", _noop_write_cache)

    rc = main([
        "--ticker", "USAR",
        "--option-root", str(tmp_path),
        "--data-dir", str(tmp_path / "board"),
        "--mode", "incremental",
        "--new-date", "2026-01-05",
    ])
    assert rc == 0
    assert seen.get("new_dates") == [pd.Timestamp("2026-01-05")], (
        f"incremental should pass [Timestamp('2026-01-05')], got: {seen}"
    )


def test_incremental_mode_empty_new_dates(tmp_path, monkeypatch):
    """--mode incremental with no --new-date should pass new_dates=[]."""
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.fetch_yahoo_ohlc",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("yahoo called")),
    )
    seen: dict = {}
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.apply_signal_update",
        lambda ticker, new_dates, option_root, settings=None: seen.update(new_dates=new_dates) or [],
    )
    monkeypatch.setattr("jobs.options_cache_rebuild.write_options_cache", _noop_write_cache)

    rc = main([
        "--ticker", "USAR",
        "--option-root", str(tmp_path),
        "--data-dir", str(tmp_path / "board"),
        "--mode", "incremental",
    ])
    assert rc == 0
    assert seen.get("new_dates") == []


def test_full_mode_ignores_new_date_flag(tmp_path, monkeypatch):
    """--mode full should ignore --new-date and call apply_signal_update with new_dates=None."""
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.fetch_yahoo_ohlc",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("yahoo called")),
    )
    seen: dict = {}
    monkeypatch.setattr(
        "jobs.options_cache_rebuild.apply_signal_update",
        lambda ticker, new_dates, option_root, settings=None: seen.update(new_dates=new_dates) or [],
    )
    monkeypatch.setattr("jobs.options_cache_rebuild.write_options_cache", _noop_write_cache)

    rc = main([
        "--ticker", "USAR",
        "--option-root", str(tmp_path),
        "--data-dir", str(tmp_path / "board"),
        "--mode", "full",
        "--new-date", "2026-01-05",
    ])
    assert rc == 0
    assert seen.get("new_dates") is None, "full mode should ignore --new-date"
