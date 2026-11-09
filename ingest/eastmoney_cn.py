"""东方财富数据中心：融资融券账户、IPO 审核、股东增减持。"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

logger = logging.getLogger(__name__)

DATACENTER = "https://datacenter-web.eastmoney.com/api/data/v1/get"
_UA = {"User-Agent": "Mozilla/5.0"}


def _get_json(params: dict[str, str]) -> dict[str, Any]:
    url = DATACENTER + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=40) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("eastmoney payload is not an object")
    return payload


def _page_params(
    report: str,
    sort: str,
    page: int,
    *,
    columns: str,
    extra: dict[str, str] | None,
    page_size: int,
) -> dict[str, str]:
    params = {
        "reportName": report,
        "columns": columns,
        "pageSize": str(page_size),
        "pageNumber": str(page),
        "sortColumns": sort,
        "sortTypes": "-1",
        "source": "WEB",
        "client": "WEB",
    }
    if extra:
        params.update(extra)
    return params


def _read_page(report: str, params: dict[str, str]) -> tuple[list[dict[str, Any]], int]:
    payload = _get_json(params)
    if payload.get("success") is False:
        raise RuntimeError(f"eastmoney {report} page {params.get('pageNumber')} failed")
    result = payload.get("result") or {}
    data = result.get("data") or []
    if not isinstance(data, list):
        raise RuntimeError(f"eastmoney {report} missing data")
    return data, int(result.get("pages") or 1)


def fetch_report_pages(
    report: str,
    sort: str,
    *,
    columns: str = "ALL",
    extra: dict[str, str] | None = None,
    page_size: int = 500,
) -> list[dict[str, Any]]:
    """按页拉完一个 datacenter 报表。第一页之后并行拉，空页或 success=false 时抛错。"""
    first, pages = _read_page(
        report,
        _page_params(report, sort, 1, columns=columns, extra=extra, page_size=page_size),
    )
    logger.info("eastmoney %s page 1/%s rows %s", report, pages, len(first))
    if pages <= 1 or not first:
        return first
    by_page: dict[int, list[dict[str, Any]]] = {1: first}

    def load(page: int) -> tuple[int, list[dict[str, Any]]]:
        data, _pages = _read_page(
            report,
            _page_params(report, sort, page, columns=columns, extra=extra, page_size=page_size),
        )
        return page, data

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(load, page) for page in range(2, pages + 1)]
        done = 1
        for fut in as_completed(futures):
            page, data = fut.result()
            by_page[page] = data
            done += 1
            if done % 25 == 0 or done == pages:
                logger.info("eastmoney %s pages %s/%s", report, done, pages)
    rows: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        rows.extend(by_page.get(page) or [])
    logger.info("eastmoney %s rows %s", report, len(rows))
    return rows


def fetch_margin_rows() -> list[dict[str, Any]]:
    return fetch_report_pages("RPTA_WEB_MARGIN_DAILYTRADE", "STATISTICS_DATE")


def fetch_ipo_rows() -> list[dict[str, Any]]:
    return fetch_report_pages(
        "RPT_IPO_INFOALLNEW",
        "ACCEPT_DATE",
        columns="ORG_CODE,ACCEPT_DATE,PREDICT_LISTING_MARKET",
    )


def fetch_holder_rows(since: str | None = None) -> list[dict[str, Any]]:
    extra = {
        "quoteColumns": "f2~01~SECURITY_CODE~NEWEST_PRICE,f3~01~SECURITY_CODE~CHANGE_RATE_QUOTES",
    }
    if since:
        extra["filter"] = f"(NOTICE_DATE>='{since}')"
    return fetch_report_pages("RPT_SHARE_HOLDER_INCREASE", "NOTICE_DATE", extra=extra)
