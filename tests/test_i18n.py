import json
from pathlib import Path

I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"
LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko"]


def _flatten(obj, prefix=""):
    items = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            items.extend(_flatten(v, f"{prefix}.{k}" if prefix else k))
    else:
        items.append(prefix)
    return items


def test_i18n_files_share_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    base = set(_flatten(packs["zh-CN"]))
    assert "markets.us_spx_vix" in base
    assert "regime.low_vol" in base
    for lang in LANGS[1:]:
        assert set(_flatten(packs[lang])) == base, lang
