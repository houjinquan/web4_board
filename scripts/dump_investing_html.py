from __future__ import annotations

import re

import httpx

url = "https://hk.investing.com/indices/hscei-volatility-historical-data"
h = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0",
    "Accept-Language": "zh-HK,zh;q=0.9",
}
text = httpx.get(url, headers=h, timeout=30).text
for pat in [
    r"instrument[_-]?id[^0-9]{0,20}(\d{3,8})",
    r"pair[_-]?id[^0-9]{0,20}(\d{3,8})",
    r"historical/(\d{3,8})",
    r'"id"\s*:\s*(\d{3,8})',
]:
    hits = re.findall(pat, text, flags=re.I)
    print(pat, hits[:10], "count", len(hits))

# save snippet around hscei
idx = text.lower().find("hscei")
print("hscei idx", idx)
if idx >= 0:
    print(text[idx - 200 : idx + 400])
