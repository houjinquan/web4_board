from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"


def test_macro_tabs_js_order():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "growth", "supply", "cn"]' in state
