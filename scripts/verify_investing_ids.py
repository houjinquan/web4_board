"""Verify Investing instrument IDs return expected vol closes."""
from __future__ import annotations

from datetime import date, timedelta

import httpx

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

CANDIDATES = {
    "vhsi": ("49577", "hk", 19.12),
    "vhscei": ("1210471", "hk", 21.63),
    "jniv": ("28878", "www", 24.99),
}


def fetch(iid: str, domain: str) -> list[dict]:
    end = date.today()
    start = end - timedelta(days=30)
    headers = {
        **HEADERS,
        "domain-id": domain,
        "Referer": (
            f"https://{domain}.investing.com/"
            if domain != "www"
            else "https://www.investing.com/"
        ),
    }
    r = httpx.get(
        f"https://api.investing.com/api/financialdata/historical/{iid}",
        headers=headers,
        params={
            "start-date": start.isoformat(),
            "end-date": end.isoformat(),
            "time-frame": "Daily",
            "add-missing-rows": "false",
        },
        timeout=30.0,
    )
    r.raise_for_status()
    data = r.json()
    return data.get("data") or []


def main() -> None:
    for name, (iid, domain, expected) in CANDIDATES.items():
        rows = fetch(iid, domain)
        print(f"[{name}] id={iid} rows={len(rows)}")
        if not rows:
            continue
        last = rows[0] if "last_close" in str(rows[0]) else rows[-1]
        # print keys
        print("  keys", list(last.keys())[:12])
        print("  sample", last)
        close = last.get("last_close") or last.get("price") or last.get("close")
        print(f"  close={close} expected~{expected}")


if __name__ == "__main__":
    main()
