"""Discover Investing.com instrument IDs for Asian vol indices."""
from __future__ import annotations

import json
import re

import httpx

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
}

PAGES = {
    "vhsi": "https://hk.investing.com/indices/hsi-volatility",
    "vhsi_hist": "https://hk.investing.com/indices/hsi-volatility-historical-data",
    "vhscei": "https://hk.investing.com/indices/hscei-volatility",
    "vhscei_hist": "https://hk.investing.com/indices/hscei-volatility-historical-data",
    "jniv": "https://www.investing.com/indices/nikkei-volatility",
    "jniv_hist": "https://www.investing.com/indices/nikkei-volatility-historical-data",
}


def extract_candidates(html: str) -> list[str]:
    pats = [
        r'data-instrument-id="(\d+)"',
        r'data-pair-id="(\d+)"',
        r'"instrument_id"\s*:\s*"?(\d+)"?',
        r'"pairId"\s*:\s*"?(\d+)"?',
        r'"pair_id"\s*:\s*"?(\d+)"?',
        r"instrumentId[\"']?\s*[:=]\s*[\"']?(\d+)",
        r"/financialdata/historical/(\d+)",
    ]
    found: list[str] = []
    for pat in pats:
        found.extend(re.findall(pat, html, flags=re.I))
    # prefer mid-length ids
    uniq = []
    for x in found:
        if x not in uniq and 3 <= len(x) <= 8:
            uniq.append(x)
    return uniq[:15]


def try_api(iid: str, domain: str = "hk") -> tuple[int, int]:
    from datetime import date, timedelta

    end = date.today()
    start = end - timedelta(days=90)
    url = f"https://api.investing.com/api/financialdata/historical/{iid}"
    headers = {
        **HEADERS,
        "domain-id": domain,
        "Referer": f"https://{domain}.investing.com/" if domain != "www" else "https://www.investing.com/",
        "Accept": "application/json",
    }
    r = httpx.get(
        url,
        headers=headers,
        params={
            "start-date": start.isoformat(),
            "end-date": end.isoformat(),
            "time-frame": "Daily",
            "add-missing-rows": "false",
        },
        timeout=30.0,
    )
    rows = 0
    if r.status_code == 200:
        try:
            data = r.json()
            if isinstance(data, dict) and data.get("data"):
                rows = len(data["data"])
        except Exception:
            pass
    return r.status_code, rows


def main() -> None:
    for name, url in PAGES.items():
        domain = "hk" if "hk.investing" in url else "www"
        try:
            html = httpx.get(url, headers=HEADERS, timeout=30.0, follow_redirects=True).text
        except Exception as exc:
            print(name, "FETCH_ERR", exc)
            continue
        cands = extract_candidates(html)
        print(f"\n[{name}] domain={domain} cands={cands}")
        for iid in cands[:5]:
            status, rows = try_api(iid, domain=domain)
            print(f"  id={iid} api={status} rows={rows}")
            if domain == "hk" and status != 200:
                status2, rows2 = try_api(iid, domain="www")
                print(f"  id={iid} api_www={status2} rows={rows2}")


if __name__ == "__main__":
    main()
