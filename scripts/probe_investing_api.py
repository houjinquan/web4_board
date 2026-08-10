"""Extract Investing.com instrument_id and test historical API."""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

import httpx

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
    "domain-id": "hk",
    "Referer": "https://hk.investing.com/",
}

PAGES = {
    "vhsi": "https://hk.investing.com/indices/hsi-volatility-historical-data",
    "vhscei": "https://hk.investing.com/indices/hscei-volatility-historical-data",
    "vhscei_quote": "https://hk.investing.com/indices/hscei-volatility",
}


def extract_id(html: str) -> str | None:
    for pat in (
        r'data-pair-id="(\d+)"',
        r"data-instrument-id=\"(\d+)\"",
        r'"instrument_id"\s*:\s*(\d+)',
        r"instrumentId\s*:\s*(\d+)",
        r"pair_id\s*=\s*(\d+)",
    ):
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return None


def fetch_historical(instrument_id: str) -> dict:
    end = date.today()
    start = end - timedelta(days=365)
    url = f"https://api.investing.com/api/financialdata/historical/{instrument_id}"
    params = {
        "start-date": start.isoformat(),
        "end-date": end.isoformat(),
        "time-frame": "Daily",
        "add-missing-rows": "false",
    }
    r = httpx.get(url, headers=HEADERS, params=params, timeout=30.0)
    return {"status": r.status_code, "body": r.text[:500]}


def main() -> None:
    for name, url in PAGES.items():
        html = httpx.get(url, headers=HEADERS, timeout=30.0).text
        iid = extract_id(html)
        print(f"[{name}] instrument_id={iid} html_len={len(html)}")
        if iid:
            result = fetch_historical(iid)
            print(f"  api status={result['status']} sample={result['body'][:200]}")


if __name__ == "__main__":
    main()
