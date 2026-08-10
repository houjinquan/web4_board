"""Smoke-test Investing API response shape for known IDs."""
from __future__ import annotations

from datetime import date, timedelta

import httpx

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"

CASES = [
    ("49577", "hk", "https://hk.investing.com/indices/hsi-volatility-historical-data"),
    ("1210471", "hk", "https://hk.investing.com/indices/hscei-volatility-historical-data"),
    ("28878", "www", "https://www.investing.com/indices/nikkei-volatility-historical-data"),
]


def main() -> None:
    end = date.today()
    start = end - timedelta(days=45)
    for iid, domain, page in CASES:
        with httpx.Client(timeout=45.0, follow_redirects=True, headers={"User-Agent": UA}) as c:
            c.get(page)
            headers = {
                "User-Agent": UA,
                "Accept": "application/json",
                "domain-id": domain,
                "Referer": page,
            }
            r = c.get(
                f"https://api.investing.com/api/financialdata/historical/{iid}",
                headers=headers,
                params={
                    "start-date": start.isoformat(),
                    "end-date": end.isoformat(),
                    "time-frame": "Daily",
                    "add-missing-rows": "false",
                },
            )
            print(f"id={iid} domain={domain} status={r.status_code}")
            if r.status_code != 200:
                print(" body", r.text[:200])
                continue
            data = r.json()
            rows = data.get("data") if isinstance(data, dict) else None
            print(" rows", 0 if not rows else len(rows))
            if rows:
                print(" first_keys", list(rows[0].keys()))
                print(" first", rows[0])
                print(" last", rows[-1])


if __name__ == "__main__":
    main()
