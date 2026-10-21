from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sources() -> str:
    return "\n".join(
        (ROOT / name).read_text(encoding="utf-8")
        for name in ("web/js/tune.js", "web/js/app.js", "web/styles.css")
    )


def test_tune_page_contract():
    text = _sources()
    tune = (ROOT / "web/js/tune.js").read_text(encoding="utf-8")
    app = (ROOT / "web/js/app.js").read_text(encoding="utf-8")
    css = (ROOT / "web/styles.css").read_text(encoding="utf-8")
    groups = [
        'data-group="index"',
        'data-group="us_equity"',
        'data-group="asset"',
        'data-group="bond"',
    ]
    positions = [tune.index(token) for token in groups]
    assert positions == sorted(positions)
    assert "tune-head" not in tune
    assert "tune-books-row" in tune
    assert 'id="tune-confirm"' in tune
    assert 'id="tune-keep"' in tune
    assert 'id="tune-discard"' in tune
    assert 'id="tune-switch-dialog"' in tune
    assert 't("tune.switchLose")' in tune
    assert 't("tune.confirm")' in tune
    assert 't("tune.cancel")' in tune
    assert "Escape" in tune
    assert "catalog.parameters" in tune
    assert "row.min" in tune and "row.max" in tune
    assert 't("tune.rangeError"' in tune
    assert 't("tune.busy")' in tune
    assert "/api/tune/preview" in tune
    assert "/api/tune/keep" in tune
    assert "/api/tune/status" in tune
    assert "overrides" in tune
    assert 't("tune.keeping"' in tune
    assert "marketShortName" in tune
    assert "reloadAfterRefresh" in text
    assert 'state === "done"' in text or "state == \"done\"" in text
    assert "leaveTunePage" in app
    assert "justify-content: space-between" in css
    assert "tuneKeeping" in tune


def test_tune_ui_family_switch():
    tune = (ROOT / "web/js/tune.js").read_text(encoding="utf-8")
    assert 'name="tune-family"' in tune
    assert 'type="radio"' in tune
    assert "data-family" in tune
    assert "data-variant" in tune
    assert "showSwitchDialog" in tune
    assert 't("tune.switchLose")' in tune
