"""从 Investing.com（HK/WWW）拉取亚洲波动率指数。

主路径：带页面 cookie 调 historical JSON API。
兜底：Playwright 渲染历史页，解析表格或下载 CSV。
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd

from ingest.base import IngestResult

logger = logging.getLogger(__name__)

# Verified instrument IDs (2026-08-10 probe)
KNOWN_INSTRUMENTS: dict[str, dict[str, str]] = {
    "hsi-volatility": {
        "instrument_id": "49577",
        "domain": "hk",
        "page": "https://hk.investing.com/indices/hsi-volatility-historical-data",
    },
    "hscei-volatility": {
        "instrument_id": "1210471",
        "domain": "hk",
        "page": "https://hk.investing.com/indices/hscei-volatility-historical-data",
    },
    "nikkei-volatility": {
        "instrument_id": "28878",
        "domain": "www",
        "page": "https://www.investing.com/indices/nikkei-volatility-historical-data",
    },
    # alias used in earlier config
    "nikkei-volatility-index": {
        "instrument_id": "28878",
        "domain": "www",
        "page": "https://www.investing.com/indices/nikkei-volatility-historical-data",
    },
}

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _headers(domain: str, referer: str) -> dict[str, str]:
    return {
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
        "domain-id": domain,
        "Referer": referer,
        "Origin": (
            f"https://{domain}.investing.com"
            if domain != "www"
            else "https://www.investing.com"
        ),
    }


def _to_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def _vol_record(dt: pd.Timestamp, close, open_=None, high=None, low=None) -> dict | None:
    close_f = _to_float(close)
    if dt is None or close_f is None:
        return None
    rec: dict = {"date": dt, "vol_close": close_f}
    open_f = _to_float(open_)
    high_f = _to_float(high)
    low_f = _to_float(low)
    if open_f is not None:
        rec["vol_open"] = open_f
    if high_f is not None:
        rec["vol_high"] = high_f
    if low_f is not None:
        rec["vol_low"] = low_f
    return rec


def _to_naive_date(value) -> pd.Timestamp | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        # Investing rowDateRaw is unix seconds
        unit = "s" if value < 1e12 else "ms"
        dt = pd.to_datetime(value, unit=unit, utc=True)
    else:
        dt = pd.to_datetime(str(value), errors="coerce", utc=True)
    if pd.isna(dt):
        return None
    if getattr(dt, "tzinfo", None) is not None or str(getattr(dt, "tz", None)) != "None":
        try:
            dt = dt.tz_convert(None)
        except (TypeError, AttributeError):
            dt = dt.tz_localize(None)
    return pd.Timestamp(dt).normalize()


def _parse_api_rows(rows: list[dict]) -> pd.DataFrame:
    records = []
    for row in rows:
        raw_date = (
            row.get("rowDateTimestamp")
            or row.get("rowDateRaw")
            or row.get("rowDate")
            or row.get("date")
        )
        rec = _vol_record(
            _to_naive_date(raw_date),
            row.get("last_closeRaw")
            or row.get("last_close")
            or row.get("price")
            or row.get("close"),
            row.get("last_openRaw") or row.get("last_open") or row.get("open"),
            row.get("last_maxRaw") or row.get("last_max") or row.get("high"),
            row.get("last_minRaw") or row.get("last_min") or row.get("low"),
        )
        if rec is None:
            continue
        records.append(rec)
    if not records:
        return pd.DataFrame(columns=["date", "vol_close"])
    df = pd.DataFrame(records).drop_duplicates("date").sort_values("date")
    return df.reset_index(drop=True)


def extract_instrument_id(html: str) -> str | None:
    """从历史页 HTML 抽出 instrument_id，供 API 使用。"""
    pats = [
        r'data-instrument-id="(\d+)"',
        r'"instrument_id"\s*:\s*"?(\d+)"?',
        r"instrumentId[\"']?\s*[:=]\s*[\"']?(\d+)",
        r"/financialdata/historical/(\d+)",
    ]
    for pat in pats:
        m = re.search(pat, html, flags=re.I)
        if m:
            return m.group(1)
    return None


def fetch_investing_api(
    slug: str,
    start: str,
    end: str | None = None,
    instrument_id: str | None = None,
) -> IngestResult:
    """按约 1 年分块拉历史，降低 403；多域名重试。"""
    meta = KNOWN_INSTRUMENTS.get(slug)
    if meta is None and not instrument_id:
        return IngestResult(
            pd.DataFrame(), None, f"investing:{slug}", False, "unknown slug"
        )

    domain = (meta or {}).get("domain", "www")
    page = (meta or {}).get(
        "page", f"https://www.investing.com/indices/{slug}-historical-data"
    )
    iid = instrument_id or (meta or {}).get("instrument_id", "")
    end_d = end or date.today().isoformat()
    source = f"investing_api:{slug}:{iid}"

    try:
        with httpx.Client(timeout=45.0, follow_redirects=True, headers={"User-Agent": UA}) as client:
            # warm cookies
            page_resp = client.get(page)
            page_resp.raise_for_status()
            if not iid:
                iid = extract_instrument_id(page_resp.text) or ""
            if not iid:
                return IngestResult(
                    pd.DataFrame(), None, source, False, "instrument_id not found"
                )

            # Chunk by ~1 year to reduce 403 risk and cover backfill
            start_dt = pd.to_datetime(start)
            end_dt = pd.to_datetime(end_d)
            chunks: list[pd.DataFrame] = []
            cursor = start_dt
            while cursor <= end_dt:
                chunk_end = min(cursor + pd.DateOffset(days=360), end_dt)
                api_url = f"https://api.investing.com/api/financialdata/historical/{iid}"
                # try configured domain then www
                last_err = None
                ok_chunk = False
                for try_domain in dict.fromkeys([domain, "www", "hk"]):
                    headers = _headers(try_domain, page)
                    r = client.get(
                        api_url,
                        headers=headers,
                        params={
                            "start-date": cursor.date().isoformat(),
                            "end-date": chunk_end.date().isoformat(),
                            "time-frame": "Daily",
                            "add-missing-rows": "false",
                        },
                    )
                    if r.status_code == 403:
                        last_err = "403"
                        continue
                    if r.status_code != 200:
                        last_err = f"status {r.status_code}"
                        continue
                    payload = r.json()
                    rows = payload.get("data") if isinstance(payload, dict) else None
                    if not rows:
                        last_err = "empty data"
                        continue
                    df = _parse_api_rows(rows)
                    if df.empty:
                        last_err = "parse empty"
                        continue
                    chunks.append(df)
                    ok_chunk = True
                    break
                if not ok_chunk:
                    logger.warning(
                        "investing api chunk failed slug=%s id=%s range=%s..%s err=%s",
                        slug,
                        iid,
                        cursor.date(),
                        chunk_end.date(),
                        last_err,
                    )
                cursor = chunk_end + pd.Timedelta(days=1)

        if not chunks:
            return IngestResult(
                pd.DataFrame(), None, source, False, "api returned no rows"
            )
        out = (
            pd.concat(chunks, ignore_index=True)
            .drop_duplicates("date")
            .sort_values("date")
            .reset_index(drop=True)
        )
        out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None).dt.normalize()
        cutoff = pd.to_datetime(start).tz_localize(None).normalize()
        out = out[out["date"] >= cutoff]
        if out.empty:
            return IngestResult(pd.DataFrame(), None, source, False, "no rows after cutoff")
        latest = {"vol_close": float(out["vol_close"].iloc[-1])}
        return IngestResult(out, latest, source, True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, source, False, str(exc))


def parse_investing_rendered_table(html: str) -> pd.DataFrame:
    """解析中英日期格式的 Investing 历史表（Price, Open, High, Low）。"""
    extra = (
        r"(?:\s*<td[^>]*>\s*([\d.,]+)\s*</td>)?"
        r"(?:\s*<td[^>]*>\s*([\d.,]+)\s*</td>)?"
        r"(?:\s*<td[^>]*>\s*([\d.,]+)\s*</td>)?"
    )
    records = []
    cn_rows = re.findall(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日</td>\s*"
        r"<td[^>]*>\s*([\d.,]+)\s*</td>" + extra,
        html,
        flags=re.I,
    )
    for y, m, d, close, open_, high, low in cn_rows:
        rec = _vol_record(
            pd.Timestamp(int(y), int(m), int(d)), close, open_, high, low
        )
        if rec:
            records.append(rec)
    iso_rows = re.findall(
        r"<td[^>]*>(\d{4}-\d{2}-\d{2})</td>\s*<td[^>]*>\s*([\d.,]+)\s*</td>"
        + extra,
        html,
        flags=re.I,
    )
    for dt, close, open_, high, low in iso_rows:
        rec = _vol_record(pd.to_datetime(dt), close, open_, high, low)
        if rec:
            records.append(rec)
    if not records:
        return pd.DataFrame(columns=["date", "vol_close"])
    df = pd.DataFrame(records).drop_duplicates("date").sort_values("date")
    return df.reset_index(drop=True)


def parse_investing_csv(text: str) -> pd.DataFrame:
    """解析 Download CSV：Date,Price,Open,High,Low,..."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return pd.DataFrame(columns=["date", "vol_close"])
    records = []
    for ln in lines[1:]:
        parts = [p.strip().strip('"') for p in ln.split(",")]
        if len(parts) < 2:
            continue
        dt = pd.to_datetime(parts[0], errors="coerce")
        if pd.isna(dt):
            continue
        rec = _vol_record(
            pd.Timestamp(dt).normalize(),
            parts[1],
            parts[2] if len(parts) > 2 else None,
            parts[3] if len(parts) > 3 else None,
            parts[4] if len(parts) > 4 else None,
        )
        if rec:
            records.append(rec)
    if not records:
        return pd.DataFrame(columns=["date", "vol_close"])
    return (
        pd.DataFrame(records)
        .drop_duplicates("date")
        .sort_values("date")
        .reset_index(drop=True)
    )


def _launch_visible_browser(playwright):
    """Cloudflare 拦无头浏览器，也拦带自动化标记的窗口。可见 Edge 且去掉该标记才能打开历史页。"""
    last_exc: Exception | None = None
    common = {
        "headless": False,
        "ignore_default_args": ["--enable-automation"],
        "args": ["--disable-blink-features=AutomationControlled"],
    }
    for extra in ({"channel": "msedge"}, {}):
        kwargs = {**common, **extra}
        try:
            return playwright.chromium.launch(**kwargs)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning("visible browser launch failed %s: %s", extra or "chromium", exc)
    raise RuntimeError(f"visible browser unavailable: {last_exc}")


def parse_investing_text_table(text: str) -> pd.DataFrame:
    """解析历史页正文。当前表格是「日期 收市 开市 高 低」，不在 td 里。"""
    records = []
    for y, m, d, close, open_, high, low in re.findall(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)",
        text,
    ):
        rec = _vol_record(
            pd.Timestamp(int(y), int(m), int(d)), close, open_, high, low
        )
        if rec:
            records.append(rec)
    if not records:
        return pd.DataFrame(columns=["date", "vol_close"])
    return (
        pd.DataFrame(records)
        .drop_duplicates("date")
        .sort_values("date")
        .reset_index(drop=True)
    )


def _response_blocked(page, response) -> bool:
    """Cloudflare 有时给自动化 Edge 的第一屏就是正文 403，刷新后才是历史页。"""
    status = response.status if response is not None else None
    if status == 403:
        return True
    try:
        text = page.inner_text("body").strip()
    except Exception:  # noqa: BLE001
        return False
    return text == "403" or text.startswith("403\n") or text.startswith("403 ")


def fetch_investing_playwright(slug: str, start: str) -> IngestResult:
    """用可见 Edge 打开历史页；表格行太少则尝试点下载。"""
    meta = KNOWN_INSTRUMENTS.get(slug)
    if meta is None:
        return IngestResult(
            pd.DataFrame(), None, f"investing_pw:{slug}", False, "unknown slug"
        )
    page_url = meta["page"]
    source = f"investing_pw:{slug}"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return IngestResult(
            pd.DataFrame(),
            None,
            source,
            False,
            "playwright not installed",
        )

    try:
        with sync_playwright() as p:
            browser = _launch_visible_browser(p)
            # 默认上下文。另建 context 并改 locale 时，这次会被 Cloudflare 回 403。
            page = browser.new_page()
            response = page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
            for _ in range(2):
                if not _response_blocked(page, response):
                    break
                logger.warning("investing page blocked for %s; reloading", slug)
                page.wait_for_timeout(1000)
                response = page.reload(wait_until="domcontentloaded", timeout=60000)
            if _response_blocked(page, response):
                browser.close()
                return IngestResult(
                    pd.DataFrame(), None, source, False, "edge page stayed 403"
                )
            try:
                page.wait_for_function(
                    "() => /\\d{4}年\\d{1,2}月\\d{1,2}日/.test(document.body.innerText)",
                    timeout=15000,
                )
            except Exception:  # noqa: BLE001
                logger.warning("investing history table did not appear for %s", slug)
            html = page.content()
            df = parse_investing_rendered_table(html)
            text_df = parse_investing_text_table(page.inner_text("body"))
            if len(text_df) > len(df):
                df = text_df

            # try download button if table sparse
            if len(df) < 10:
                download_btn = page.locator("text=下载").first
                if download_btn.count() == 0:
                    download_btn = page.locator("text=Download").first
                if download_btn.count() > 0:
                    try:
                        with page.expect_download(timeout=15000) as dl_info:
                            download_btn.click()
                        download = dl_info.value
                        tmp = Path(download.path() or "")
                        if tmp.exists():
                            text = tmp.read_text(encoding="utf-8", errors="ignore")
                            csv_df = parse_investing_csv(text)
                            if len(csv_df) > len(df):
                                df = csv_df
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("playwright download failed: %s", exc)

            browser.close()

        if df.empty:
            return IngestResult(pd.DataFrame(), None, source, False, "empty table")
        cutoff = pd.to_datetime(start)
        df = df[df["date"] >= cutoff]
        if df.empty:
            return IngestResult(pd.DataFrame(), None, source, False, "no rows after cutoff")
        latest = {"vol_close": float(df["vol_close"].iloc[-1])}
        return IngestResult(df, latest, source, True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, source, False, str(exc))


def api_bars_sufficient(
    n_rows: int,
    start: str,
    end: str | None = None,
) -> bool:
    """按请求日历跨度判断 API 行数是否够用，避免增量短窗误踢 Playwright。

    - 跨度 ≤14 日（含 overlap≈5）：非空即信
    - 更长：要求 min(20, 约略期望交易日的一半)
    """
    if n_rows < 1:
        return False
    start_dt = pd.to_datetime(start)
    end_dt = pd.to_datetime(end or date.today().isoformat())
    span_days = max(int((end_dt - start_dt).days), 0)
    if span_days <= 14:
        return True
    expected = max(int(span_days * 5 / 7), 1)
    need = min(20, max(expected // 2, 1))
    return n_rows >= need


def fetch_investing_vol_series(slug: str, start: str) -> IngestResult:
    """先开可见浏览器。httpx 先请求历史页会让紧接着的 Edge 也收到 403。"""
    pw = fetch_investing_playwright(slug, start)
    if pw.ok and api_bars_sufficient(len(pw.bars), start):
        return pw
    # 浏览器已被 403 挡住时，不要再用 httpx 打同一页，否则下一次 Edge 还会被挡住。
    if pw.error and "403" in pw.error:
        return pw
    api = fetch_investing_api(slug, start)
    if api.ok and (not pw.ok or api_bars_sufficient(len(api.bars), start)):
        if not pw.ok or len(api.bars) >= len(pw.bars):
            return api
    if pw.ok:
        return pw
    browser_err = pw.error or "playwright failed"
    if api.error:
        browser_err = f"{browser_err}; api: {api.error}"
    return IngestResult(pd.DataFrame(), None, pw.source, False, browser_err)
