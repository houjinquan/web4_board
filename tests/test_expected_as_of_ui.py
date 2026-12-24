# -*- coding: utf-8 -*-
"""Date-lag pill markers + ECharts tooltip toggle (frontend contracts)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("zh-CN", "zh-TW", "en", "ja", "ko")


def test_i18n_date_lag_and_tooltip_toggle_keys():
    for lang in LANGS:
        pack = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert pack["pill"]["dateLagSuffix"]
        assert "{actual}" in pack["pill"]["dateLagTitle"]
        assert "{expected}" in pack["pill"]["dateLagTitle"]
        assert pack["tooltipToggle"]["on"]
        assert pack["tooltipToggle"]["off"]


def test_home_pill_wires_date_lag_classes():
    home = (ROOT / "web" / "js" / "home.js").read_text(encoding="utf-8")
    assert 'from "./expectedAsOf.js"' in home
    assert "pill-date-lag-mark" in home
    assert "pill-date-stale" in home
    assert "pill.dateLagSuffix" in home
    assert "isAdmin()" in home


def test_tooltip_toggle_header_and_gate():
    core = (ROOT / "web" / "js" / "core.js").read_text(encoding="utf-8")
    assert "echartsTooltipsEnabled" in core
    assert "renderTooltipToggle" in core
    assert "TOOLTIP_PREF_KEY" in core
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="tooltip-toggle"' in html
    charts = (ROOT / "web" / "js" / "charts.js").read_text(encoding="utf-8")
    assert "showContent: tipsOn" in charts or "showContent: echartsTooltipsEnabled()" in charts
    assert "show: true" in charts
    assert "canSeeTooltips()" not in charts


def test_refresh_last_is_compact_help_after_menu():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    menu_at = html.find('id="refresh-menu"')
    last_at = html.find('id="refresh-last"')
    assert menu_at != -1 and last_at != -1 and menu_at < last_at
    refresh = (ROOT / "web" / "js" / "refresh.js").read_text(encoding="utf-8")
    assert "isAdmin()" in refresh
    assert 't("refresh.lastHelp")' in refresh
    assert "summary.textContent = \"?\"" in refresh or "summary.textContent = '?'" in refresh


def test_expected_as_of_js_logic():
    script = r"""
import {
  expectedAsOf, isAsOfLagging, previousTradingDay, isTradingDay, addCalendarDays,
} from './web/js/expectedAsOf.js';

const us = { id: 'us_spx_vix', job_group: 'us', timezone: 'America/New_York' };
const jp = { id: 'jp_n225_jniv', job_group: 'asia', timezone: 'Asia/Tokyo' };
const hk = { id: 'hk_hsi_vhsi', job_group: 'asia', timezone: 'Asia/Hong_Kong' };
const cn = { id: 'cn_50etf_qvix', job_group: 'asia', timezone: 'Asia/Shanghai' };

const cases = [];
// Wed 2025-12-03 BJ: US expects prior trading day Tue 2025-12-02; Asia expects today.
cases.push(['us_wed', expectedAsOf(us, '2025-12-03'), '2025-12-02']);
cases.push(['jp_wed', expectedAsOf(jp, '2025-12-03'), '2025-12-03']);
cases.push(['hk_wed', expectedAsOf(hk, '2025-12-03'), '2025-12-03']);
cases.push(['cn_wed', expectedAsOf(cn, '2025-12-03'), '2025-12-03']);
// Monday: US -> Friday
cases.push(['us_mon', expectedAsOf(us, '2025-12-01'), '2025-11-28']);
// US Thanksgiving 2025-11-27: previous trading day before Fri 2025-11-28 is Wed 2025-11-26
cases.push(['us_after_thanks', expectedAsOf(us, '2025-11-28'), '2025-11-26']);
// CN National Day week: 2025-10-08 is still holiday in our table; expect prior open
cases.push(['cn_holiday', expectedAsOf(cn, '2025-10-07'), previousTradingDay('2025-10-07', 'cn')]);
cases.push(['lag_empty', isAsOfLagging(null, '2025-12-02'), true]);
cases.push(['lag_behind', isAsOfLagging('2025-12-01', '2025-12-02'), true]);
cases.push(['lag_ok', isAsOfLagging('2025-12-02', '2025-12-02'), false]);
cases.push(['weekend', isTradingDay('2025-11-29', 'us'), false]);
cases.push(['add', addCalendarDays('2025-12-01', -1), '2025-11-30']);

const failed = cases.filter(([_, got, want]) => got !== want);
if (failed.length) {
  console.error(JSON.stringify(failed, null, 2));
  process.exit(1);
}
console.log('ok', cases.length);
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "ok" in proc.stdout
