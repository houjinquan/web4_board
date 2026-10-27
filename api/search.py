"""Board-wide search helpers (markets / macro / options)."""

from __future__ import annotations

from typing import Any


def _match(needle: str, *values: Any) -> bool:
    return any(needle in str(value).casefold() for value in values if value is not None)


def search_board(
    query: str,
    *,
    markets: list[dict[str, Any]],
    macro: list[dict[str, Any]],
    options: list[dict[str, Any]],
) -> dict[str, list[dict[str, str]]]:
    needle = query.strip().casefold()
    if not needle:
        return {"markets": [], "macro": [], "options": []}

    market_hits = [
        {
            "id": str(item["id"]),
            "label": str(item.get("label") or item.get("display_name") or item["id"]),
            "href": f"#/m/{item['id']}",
        }
        for item in markets
        if _match(needle, item.get("id"), item.get("label"), item.get("display_name"), item.get("board"))
    ]
    macro_hits = [
        {
            "id": str(item["id"]),
            "label": str(item.get("label") or item["id"]),
            "href": str(item.get("href") or f"#/macro/i/{item['id']}"),
        }
        for item in macro
        if _match(needle, item.get("id"), item.get("label"), item.get("tab"), item.get("family"))
    ]
    option_hits = [
        {
            "id": str(item["id"]),
            "label": str(item.get("label") or item["id"]),
            "href": f"#/options/{item['id']}",
        }
        for item in options
        if _match(needle, item.get("id"), item.get("label"))
    ]
    return {"markets": market_hits, "macro": macro_hits, "options": option_hits}
