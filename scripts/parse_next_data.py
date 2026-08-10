import json
import re

import httpx

url = "https://hk.investing.com/indices/hscei-volatility-historical-data"
text = httpx.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', text, re.S)
print("__NEXT_DATA__", bool(m))
if m:
    data = json.loads(m.group(1))
    blob = json.dumps(data)
    for key in ["1210471", "VHSCEI", "hscei-volatility", "historicalPrices", "instrumentId"]:
        print(key, blob.find(key))
    # walk for instrument
    props = data.get("props", {}).get("pageProps", {})
    print("pageProps keys", list(props.keys())[:20])
