import json

from api.refresh_stamps import (
    options_prices_is_fresh,
    read_stamps,
    remember,
)


def test_read_stamps_migrates_legacy_options_to_prices_only(tmp_path):
    path = tmp_path / "cache" / "refresh_stamps.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"options": "2026-10-29"}), encoding="utf-8")

    stamps = read_stamps(tmp_path)

    assert options_prices_is_fresh(stamps, "2026-10-29")
    assert "options_history" not in stamps


def test_remember_options_prices_does_not_create_history_stamp(tmp_path):
    remember(tmp_path, options_prices=True)

    stamps = read_stamps(tmp_path)
    assert options_prices_is_fresh(stamps)
    assert "options_history" not in stamps
