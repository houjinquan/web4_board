"""刷新编排：拉数或仅重建 cache，并写入 refresh_status.json。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api.expected_as_of import expected_as_of, is_as_of_lagging, today_bj_date_string
from api.refresh_job_status import RefreshJobStatus
from api.refresh_mode import ingest_enabled
from api.refresh_stamps import (
    forget_markets,
    market_is_fresh,
    rates_is_fresh,
    read_stamps,
    remember,
)
from config import MarketConfig, Settings, load_markets, load_settings
from ingest.brk import refresh_brk_price
from ingest.inverse_etf import inverse_etf_symbol, refresh_inverse_etfs_for_markets
from ingest.ifund import CN_MARKET_IDS
from ingest.macro_orchestrator import (
    MACRO_DAILY_FREQUENCIES,
    iter_raw_series,
    refresh_all_macro,
)
from ingest.orchestrator import refresh_market, refresh_margin_overlay
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from metrics.term_ratio import TERM_BASE_ID, TERM_BOARD
from scripts.sync_to_aliyun import (
    maybe_auto_sync,
    vol_scope_refresh_relpaths,
)
from storage.file_lock import write_json_atomic
from storage.ohlc_audit import audit_all, warn_if_unhealthy

logger = logging.getLogger(__name__)

BOARDS = ("index", "term", "us_equity", "asset", "bond")


class RefreshCancelled(Exception):
    """任务在市场/步骤边界响应取消。"""


_VOL_STATUS = RefreshJobStatus("refresh_status.json", cancelled_exc=RefreshCancelled)


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return _VOL_STATUS.path(data_dir)


def _last_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "refresh_last.json"


def empty_refresh_last() -> dict:
    """最近一次波动率刷新结果模板。"""
    return {
        "started_at_bj": None,
        "finished_at_bj": None,
        "scope": None,
        "board": None,
        "market_id": None,
        "force": False,
        "state": None,
        "succeeded": [],
        "failed": [],
        "skipped": [],
        "rates_succeeded": False,
        "rates_failed": False,
    }


def read_refresh_last(data_dir: Path) -> dict:
    """读最近一次刷新结果；缺文件或坏 JSON 返回空模板。"""
    path = _last_path(data_dir)
    base = empty_refresh_last()
    if not path.exists():
        return base
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return base
    if not isinstance(raw, dict):
        return base
    out = {**base, **{k: raw[k] for k in base if k in raw}}
    for key in ("succeeded", "skipped"):
        val = out.get(key)
        out[key] = [str(x) for x in val] if isinstance(val, list) else []
    failed = out.get("failed")
    cleaned: list[dict] = []
    if isinstance(failed, list):
        for item in failed:
            if isinstance(item, dict) and item.get("id"):
                cleaned.append({"id": str(item["id"]), "error": str(item.get("error") or "")})
            elif isinstance(item, str) and item:
                cleaned.append({"id": item, "error": ""})
    out["failed"] = cleaned
    out["force"] = bool(out.get("force"))
    out["rates_succeeded"] = bool(out.get("rates_succeeded"))
    out["rates_failed"] = bool(out.get("rates_failed"))
    return out


def write_refresh_last(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_last_path(data_dir), payload)


def idle_refresh_status() -> dict:
    """空闲状态模板，刷新开始时在此基础上改 state。"""
    return _VOL_STATUS.idle()


def request_refresh_cancel(data_dir: Path) -> dict:
    """请求取消；非 running 时幂等返回当前状态。"""
    return _VOL_STATUS.request_cancel(data_dir)


def mark_refresh_cancelled(data_dir: Path) -> None:
    _VOL_STATUS.mark_cancelled(data_dir)


def raise_if_refresh_cancelled(data_dir: Path) -> None:
    _VOL_STATUS.raise_if_cancelled(data_dir)


def read_refresh_status(data_dir: Path) -> dict:
    """读刷新进度；文件不存在视为 idle。"""
    return _VOL_STATUS.read(data_dir)


def write_refresh_status(data_dir: Path, payload: dict) -> None:
    """原子写入进度，避免前端读到半截 JSON。"""
    _VOL_STATUS.write(data_dir, payload)


def reconcile_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    """running 但锁已释放：视为空闲并写回，避免前端无限转圈。"""
    return _VOL_STATUS.reconcile(data_dir, lock_held=lock_held)


def indicator_label_id(raw_id: str) -> str:
    """raw 序列对应的看板指标 id，用来显示中文名。没有指标时退回 raw id。"""
    from config import load_macro

    for ind in load_macro().indicators:
        if ind.raw == raw_id:
            return ind.id
    return raw_id


def _mark_current(
    data_dir: Path,
    *,
    page: str,
    item_id: str | None,
    done: int,
    total: int,
) -> None:
    current = read_refresh_status(data_dir)
    current["page"] = page
    current["item_id"] = item_id
    current["progress"] = {"done": done, "total": total}
    write_refresh_status(data_dir, current)


def _preserve_cancel(data_dir: Path, payload: dict) -> dict:
    """后台任务重写 running 状态时保留已发出的取消请求。"""
    return _VOL_STATUS.preserve_cancel(data_dir, payload)


def markets_for_daily_refresh(markets: list[MarketConfig]) -> list[MarketConfig]:
    """日度批量刷新不含 50ETF / 300ETF。单卡刷新和 backfill 仍包含它们。"""
    return [market for market in markets if market.id not in CN_MARKET_IDS]


def markets_for_asia_refresh(markets: list[MarketConfig] | None = None) -> list[MarketConfig]:
    """亚盘强制刷新：job_group=asia 且排除 A 股两只（与亚盘日内 CLI 同一过滤）。"""
    universe = markets if markets is not None else load_markets()
    return [
        market
        for market in universe
        if market.job_group == "asia" and market.id not in CN_MARKET_IDS
    ]


def refresh_all_total() -> int:
    """页头刷新步数：日度市场 + 日度利率 raw 序列。不含 50ETF / 300ETF。"""
    return len(markets_for_daily_refresh(load_markets())) + len(
        iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES)
    )


def refresh_asia_total(markets: list[MarketConfig] | None = None) -> int:
    """页头「刷新亚盘」步数：不含利率。"""
    return len(markets_for_asia_refresh(markets))


def _refresh_daily_rates(
    data_dir: Path,
    *,
    progress_offset: int,
    progress_total: int,
    ingest: bool | None = None,
) -> None:
    """日度利率接在已完成的市场步数之后，本身不触发同步。"""

    def progress_cb(done: int, total: int) -> None:
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)

    def on_rate_start(series, done: int, total: int) -> None:
        raise_if_refresh_cancelled(data_dir)
        _mark_current(
            data_dir,
            page="rates",
            item_id=indicator_label_id(series.id),
            done=done,
            total=total,
        )

    refresh_all_macro(
        data_dir,
        ingest=ingest,
        frequencies=MACRO_DAILY_FREQUENCIES,
        auto_sync=False,
        progress_cb=progress_cb,
        on_item_start=on_rate_start,
        progress_offset=progress_offset,
        progress_total=progress_total,
    )


class _VolStep:
    """波动率刷新里的一步。weight 是进度条上占的格数。"""

    def __init__(
        self,
        *,
        kind: str,
        skip_key: str,
        skip: bool,
        weight: int,
        page: str,
        item_id: str | None,
        market: MarketConfig | None,
    ) -> None:
        self.kind = kind
        self.skip_key = skip_key
        self.skip = skip
        self.weight = weight
        self.page = page
        self.item_id = item_id
        self.market = market


def read_market_as_of(data_dir: Path, market_id: str) -> str | None:
    """读 market cache 的 as_of；缺文件或坏 JSON 视为无日期。"""
    path = data_dir / "cache" / "markets" / f"{market_id}.json"
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    value = raw.get("as_of")
    return str(value) if value else None


def lagging_market_ids(
    markets: list[MarketConfig],
    data_dir: Path,
    *,
    bj_today: str | None = None,
) -> list[str]:
    """日度宇宙里 as_of 落后 expected 的 market id（顺序与入参一致）。"""
    day = bj_today or today_bj_date_string()
    out: list[str] = []
    for market in markets:
        expected = expected_as_of(market, day)
        if is_as_of_lagging(read_market_as_of(data_dir, market.id), expected):
            out.append(market.id)
    return out


def plan_vol_steps(
    markets: list[MarketConfig],
    stamps: dict,
    *,
    force: bool,
    include_rates: bool,
    force_market_ids: set[str] | None = None,
) -> list[_VolStep]:
    """force 时一步都不跳。否则只按单市场盖章跳过；板戳仅作摘要不参与 skip。利率看 rates。

    force_market_ids 非空时：只强制这些 id，其余一律 skip（忽略盖章）；用于迟滞刷新。
    """
    from strategy.spx_follow import order_markets_for_signal_follow

    markets = order_markets_for_signal_follow(markets)
    steps: list[_VolStep] = []
    for market in markets:
        if force_market_ids is not None:
            market_skipped = market.id not in force_market_ids
        else:
            market_skipped = (not force) and market_is_fresh(stamps, market.id)
        key = f"market:{market.id}" if market_skipped else ""
        steps.append(
            _VolStep(
                kind="market",
                skip_key=key,
                skip=market_skipped,
                weight=1,
                page=market.board,
                item_id=market.id,
                market=market,
            )
        )
    if include_rates:
        n_rates = len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES))
        rate_skip = (not force) and rates_is_fresh(stamps)
        steps.append(
            _VolStep(
                kind="rates",
                skip_key="rates" if rate_skip else "",
                skip=rate_skip,
                weight=n_rates,
                page="rates",
                item_id=None,
                market=None,
            )
        )
    return steps


def skip_keys(steps: list[_VolStep]) -> list[str]:
    out: list[str] = []
    for step in steps:
        if step.skip and step.skip_key and step.skip_key not in out:
            out.append(step.skip_key)
    return out


class NoLaggingMarkets(Exception):
    """scope=lagging but no market as_of is behind expected."""


@dataclass
class VolRefreshPlan:
    """One vol refresh job: universe, side effects, and skip steps.

    Built once for HTTP preview and again (same inputs) for execution so
    routes no longer invent a parallel flag matrix.
    """

    scope: str
    board: str | None
    market_id: str | None
    markets: list[MarketConfig]
    include_rates: bool
    force: bool
    force_market_ids: set[str] | None
    refresh: bool
    margin: str
    audit: bool
    sync: bool
    steps: list[_VolStep] = field(default_factory=list)
    page: str | None = None
    item_id: str | None = None

    @property
    def progress_total(self) -> int:
        return sum(step.weight for step in self.steps)

    @property
    def skipped(self) -> list[str]:
        return skip_keys(self.steps)


def build_vol_refresh_plan(
    data_dir: Path,
    *,
    scope: str,
    market_id: str | None = None,
    force: bool = False,
    ingest: bool | None = None,
    bj_today: str | None = None,
) -> VolRefreshPlan:
    """Factory for VolRefreshPlan. Ingest/Rebuild share the same market universe."""
    do_ingest = ingest_enabled() if ingest is None else ingest
    all_markets = load_markets()
    job_force = True if scope in {"market", "asia"} else bool(force)
    force_market_ids: set[str] | None = None
    include_rates = False
    page: str | None
    item_id: str | None

    if scope == "all":
        markets = markets_for_daily_refresh(all_markets)
        include_rates = True
        page = markets[0].board if markets else "vol"
        item_id = markets[0].id if markets else None
    elif scope == "asia":
        markets = markets_for_asia_refresh(all_markets)
        page = "asia"
        item_id = markets[0].id if markets else None
    elif scope == "lagging":
        markets = markets_for_daily_refresh(all_markets)
        lagging = lagging_market_ids(markets, data_dir, bj_today=bj_today)
        if not lagging:
            raise NoLaggingMarkets()
        force_market_ids = set(lagging)
        job_force = False
        page = next((m.board for m in markets if m.id == lagging[0]), "vol")
        item_id = lagging[0]
    elif scope == "market":
        if not market_id:
            raise ValueError("market_id required")
        markets = [m for m in all_markets if m.id == market_id]
        if not markets:
            raise ValueError(f"unknown market_id: {market_id}")
        page = markets[0].board
        item_id = market_id
    else:
        raise ValueError(f"unknown scope: {scope}")

    if scope == "market" and do_ingest:
        margin = "if_cn"
    else:
        margin = "never"

    steps = plan_vol_steps(
        markets,
        read_stamps(data_dir),
        force=job_force,
        include_rates=include_rates,
        force_market_ids=force_market_ids,
    )
    return VolRefreshPlan(
        scope=scope,
        board=None,
        market_id=market_id,
        markets=markets,
        include_rates=include_rates,
        force=job_force,
        force_market_ids=force_market_ids,
        refresh=do_ingest,
        margin=margin,
        audit=do_ingest,
        sync=do_ingest,
        steps=steps,
        page=page,
        item_id=item_id,
    )


def execute_vol_refresh_plan(
    plan: VolRefreshPlan,
    data_dir: Path,
    settings: Settings | None = None,
) -> None:
    """Run a VolRefreshPlan. Market scope keeps its specialized raise/sync path."""
    settings = settings or load_settings()
    if plan.scope == "market":
        mid = plan.market_id or ""
        if plan.refresh:
            run_refresh_market(mid, data_dir, settings)
        else:
            run_rebuild_market(mid, data_dir, settings)
        return
    _run_vol_scope(data_dir, settings, plan)


def _set_progress(data_dir: Path, done: int, total: int) -> None:
    current = read_refresh_status(data_dir)
    current["progress"] = {"done": done, "total": total}
    write_refresh_status(data_dir, current)


def term_market_ids() -> list[str]:
    """标普期限板的市场 id（与 VIX 基准做比值的那六只）。"""
    return [market.id for market in load_markets() if market.board == TERM_BOARD]


def rebuild_term_caches(data_dir: Path, settings: Settings) -> list[str]:
    """基准 VIX 更新后，期限的比值与叠加线要按新 VIX 重算。只读本地 parquet，不打外网。"""
    rebuilt: list[str] = []
    for market_id in term_market_ids():
        write_market_cache(data_dir, rebuild_market_cache(market_id, data_dir, settings))
        rebuilt.append(market_id)
    return rebuilt


def _commit_vol_success(
    data_dir: Path,
    universe: list[MarketConfig],
    executed_ids: set[str],
    rates_ran: bool,
) -> None:
    """成功的市场逐个盖章；板内全部已是今日章时再盖板戳（摘要用）。利率仅真跑过才盖。"""
    markets = [market_id for market_id in executed_ids]
    remember(data_dir, markets=markets, rates=rates_ran)
    stamps = read_stamps(data_dir)
    by_board: dict[str, list[str]] = {}
    for market in universe:
        by_board.setdefault(market.board, []).append(market.id)
    boards = [
        board
        for board, ids in by_board.items()
        if ids and all(market_is_fresh(stamps, market_id) for market_id in ids)
    ]
    if boards:
        remember(data_dir, boards=boards)


def _finish_vol_last(
    data_dir: Path,
    *,
    scope: str,
    board: str | None,
    market_id: str | None,
    force: bool,
    state: str,
    started_at_bj: str | None,
    succeeded: list[str],
    failed: list[dict],
    skipped: list[str],
    rates_succeeded: bool = False,
    rates_failed: bool = False,
) -> None:
    write_refresh_last(
        data_dir,
        {
            "started_at_bj": started_at_bj,
            "finished_at_bj": _now_bj(),
            "scope": scope,
            "board": board,
            "market_id": market_id,
            "force": force,
            "state": state,
            "succeeded": succeeded,
            "failed": failed,
            "skipped": skipped,
            "rates_succeeded": rates_succeeded,
            "rates_failed": rates_failed,
        },
    )


def _run_vol_scope(
    data_dir: Path,
    settings: Settings,
    plan: VolRefreshPlan,
) -> None:
    """按 VolRefreshPlan 刷或重建。跳过的步数仍计入分母。单市场失败继续。"""
    markets = plan.markets
    steps = plan.steps
    refresh = plan.refresh
    margin = plan.margin
    audit = plan.audit
    sync = plan.sync
    force = plan.force
    scope = plan.scope
    board = plan.board
    market_id = plan.market_id
    total = plan.progress_total
    keys = plan.skipped
    first_real = next((step for step in steps if not step.skip), None)
    first = first_real or (steps[0] if steps else None)
    started_at = _now_bj()
    write_refresh_status(
        data_dir,
        _preserve_cancel(
            data_dir,
            {
                **idle_refresh_status(),
                "state": "running",
                "scope": scope,
                "market_id": market_id,
                "board": board,
                "page": first.page if first else plan.page,
                "item_id": first.item_id if first else plan.item_id,
                "skipped": keys,
                "skipped_only": False,
                "progress": {"done": 0, "total": total},
                "started_at_bj": started_at,
            },
        ),
    )
    if first_real is None:
        if any(market.board == "index" for market in markets):
            try:
                refresh_brk_price(data_dir, settings)
            except Exception as exc:
                logger.warning("BRK-B refresh failed: %s", exc)
        inv_ids = [m.id for m in markets if inverse_etf_symbol(m.id)]
        if inv_ids:
            try:
                refresh_inverse_etfs_for_markets(inv_ids, data_dir, settings)
            except Exception as exc:
                logger.warning("inverse ETF refresh failed: %s", exc)
        finished = _now_bj()
        write_refresh_status(
            data_dir,
            {
                **read_refresh_status(data_dir),
                "state": "done",
                "skipped_only": True,
                "failed": [],
                "progress": {"done": total, "total": total},
                "finished_at_bj": finished,
            },
        )
        _finish_vol_last(
            data_dir,
            scope=scope,
            board=board,
            market_id=market_id,
            force=force,
            state="done",
            started_at_bj=started_at,
            succeeded=[],
            failed=[],
            skipped=keys,
        )
        return

    done = 0
    executed: set[str] = set()
    failed: list[dict] = []
    brk_ok = False
    if any(market.board == "index" for market in markets):
        try:
            refresh_brk_price(data_dir, settings)
            brk_ok = True
        except Exception as exc:
            logger.warning("BRK-B refresh failed: %s", exc)
            failed.append({"id": "brk_b", "error": str(exc)})
    inv_ids = [m.id for m in markets if inverse_etf_symbol(m.id)]
    if inv_ids:
        try:
            refresh_inverse_etfs_for_markets(inv_ids, data_dir, settings)
        except Exception as exc:
            logger.warning("inverse ETF refresh failed: %s", exc)
            failed.append({"id": "inverse_etf", "error": str(exc)})
    rates_ran = False
    rates_failed = False
    margin_ran = False
    try:
        raise_if_refresh_cancelled(data_dir)
        if refresh and (
            margin == "always"
            or (margin == "if_cn" and any(market.id in CN_MARKET_IDS for market in markets))
        ):
            refresh_margin_overlay(data_dir, settings, mode="intraday")
            margin_ran = True

        for step in steps:
            raise_if_refresh_cancelled(data_dir)
            if step.skip:
                done += step.weight
                _set_progress(data_dir, done, total)
                continue
            if step.kind == "market" and step.market is not None:
                _mark_current(
                    data_dir,
                    page=step.page,
                    item_id=step.item_id,
                    done=done,
                    total=total,
                )
                if refresh:
                    outcome = refresh_market(step.market, data_dir, settings, mode="intraday")
                    if not outcome:
                        err = getattr(outcome, "error", None) or (
                            f"拉取失败：refresh failed for {step.market.id}"
                        )
                        logger.warning("refresh failed for %s: %s", step.market.id, err)
                        failed.append({"id": step.market.id, "error": err})
                        forget_markets(data_dir, [step.market.id])
                        done += 1
                        _set_progress(data_dir, done, total)
                        continue
                else:
                    cache = rebuild_market_cache(step.market.id, data_dir, settings)
                    write_market_cache(data_dir, cache)
                executed.add(step.market.id)
                done += 1
                _set_progress(data_dir, done, total)
                continue
            try:
                _refresh_daily_rates(
                    data_dir,
                    progress_offset=done,
                    progress_total=total,
                    ingest=refresh,
                )
                rates_ran = True
            except RefreshCancelled:
                raise
            except Exception as exc:
                logger.warning("rates refresh failed: %s", exc)
                rates_failed = True
                failed.append({"id": "rates", "error": str(exc)})
            done += step.weight
            _set_progress(data_dir, done, total)
    except RefreshCancelled:
        if TERM_BASE_ID in executed:
            rebuild_term_caches(data_dir, settings)
        if executed:
            write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
            _commit_vol_success(data_dir, markets, executed, rates_ran=False)
        mark_refresh_cancelled(data_dir)
        _finish_vol_last(
            data_dir,
            scope=scope,
            board=board,
            market_id=market_id,
            force=force,
            state="cancelled",
            started_at_bj=started_at,
            succeeded=sorted(executed),
            failed=failed,
            skipped=keys,
            rates_succeeded=False,
            rates_failed=rates_failed,
        )
        return

    rebuilt_terms: list[str] = []
    if TERM_BASE_ID in executed:
        # 基准 VIX 本轮更新过：期限比值要用最新的 VIX 重算（放在循环之后，不受市场先后顺序影响）。
        rebuilt_terms = rebuild_term_caches(data_dir, settings)
    if executed or rates_ran:
        write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
        if audit:
            for msg in warn_if_unhealthy(audit_all(data_dir)):
                logger.warning(msg)
        _commit_vol_success(data_dir, markets, executed, rates_ran)

    final_state = "done_with_errors" if failed else "done"
    first_fail = failed[0]["id"] if failed else None
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": final_state,
            "skipped_only": False,
            "progress": {"done": total, "total": total},
            "finished_at_bj": _now_bj(),
            "failed_market": first_fail,
            "error": failed[0]["error"] if failed else None,
        },
    )
    _finish_vol_last(
        data_dir,
        scope=scope,
        board=board,
        market_id=market_id,
        force=force,
        state=final_state,
        started_at_bj=started_at,
        succeeded=sorted(executed),
        failed=failed,
        skipped=keys,
        rates_succeeded=rates_ran,
        rates_failed=rates_failed,
    )
    if sync and (executed or rates_ran):
        rates_ids = (
            [series.id for series in iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES)]
            if rates_ran
            else None
        )
        maybe_auto_sync(
            data_dir,
            relpaths=vol_scope_refresh_relpaths(
                set(executed) | set(rebuilt_terms),
                include_brk=brk_ok,
                include_margin=margin_ran,
                include_rates=rates_ran,
                rates_raw_ids=rates_ids,
                data_dir=data_dir,
            ),
        )


def run_refresh_all(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force: bool = False,
) -> None:
    """本机：逐个日度市场 ingest，再日度利率，最后写 summary 并 scp。不刷 50ETF / 300ETF，也不刷融资比。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(data_dir, scope="all", force=force, ingest=True)
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_refresh_asia(
    data_dir: Path,
    settings: Settings | None = None,
) -> None:
    """本机：强制刷亚盘组（日经/恒生/国企等，不含 A 股两只）。不刷利率与融资比；始终 force。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(data_dir, scope="asia", ingest=True)
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_refresh_lagging(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    bj_today: str | None = None,
) -> None:
    """只强制重刷日度宇宙里 as_of 落后的市场；已对齐的 skip。不刷利率。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(
        data_dir, scope="lagging", ingest=True, bj_today=bj_today
    )
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_rebuild_lagging(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    bj_today: str | None = None,
) -> None:
    """无外网 ingest：只对迟滞市场按 parquet 重建 cache。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(
        data_dir, scope="lagging", ingest=False, bj_today=bj_today
    )
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_rebuild_asia(
    data_dir: Path,
    settings: Settings | None = None,
) -> None:
    """无外网 ingest 时：强制按 parquet 重建亚盘组 cache。始终 force。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(data_dir, scope="asia", ingest=False)
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_refresh_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    """本机刷新单个市场；A 股市场会顺带刷融资比。失败撕章。

    期限市场先刷基准 VIX（失败只记日志，仍用本地 VIX parquet 算比值）；
    基准 VIX 本身刷新成功后，顺带重建六只期限的缓存。
    """
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    started_at = _now_bj()
    brk_ok = False
    margin_ran = False
    write_refresh_status(
        data_dir,
        _preserve_cancel(
            data_dir,
            {
                **idle_refresh_status(),
                "state": "running",
                "scope": "market",
                "market_id": market_id,
                "page": market.board,
                "item_id": market_id,
                "progress": {"done": 0, "total": 1},
                "started_at_bj": started_at,
            },
        ),
    )
    try:
        raise_if_refresh_cancelled(data_dir)
        if market.board == "index":
            try:
                refresh_brk_price(data_dir, settings)
                brk_ok = True
            except Exception as exc:
                logger.warning("BRK-B refresh failed: %s", exc)
        if inverse_etf_symbol(market_id):
            try:
                refresh_inverse_etfs_for_markets([market_id], data_dir, settings)
            except Exception as exc:
                logger.warning("inverse ETF refresh failed for %s: %s", market_id, exc)
        raise_if_refresh_cancelled(data_dir)
        if market_id in CN_MARKET_IDS:
            refresh_margin_overlay(data_dir, settings, mode="intraday")
            margin_ran = True
        if market.board == TERM_BOARD and market_id != TERM_BASE_ID:
            base = next(m for m in load_markets() if m.id == TERM_BASE_ID)
            raise_if_refresh_cancelled(data_dir)
            try:
                base_outcome = refresh_market(base, data_dir, settings, mode="intraday")
            except RefreshCancelled:
                raise
            except Exception as exc:
                base_outcome = None
                logger.warning("base VIX refresh raised for %s: %s", TERM_BASE_ID, exc)
            if not base_outcome:
                logger.warning("base VIX refresh failed for %s; using local parquet", TERM_BASE_ID)
        raise_if_refresh_cancelled(data_dir)
        outcome = refresh_market(market, data_dir, settings, mode="intraday")
    except RefreshCancelled:
        mark_refresh_cancelled(data_dir)
        _finish_vol_last(
            data_dir,
            scope="market",
            board=market.board,
            market_id=market_id,
            force=True,
            state="cancelled",
            started_at_bj=started_at,
            succeeded=[],
            failed=[],
            skipped=[],
        )
        return
    if not outcome:
        err = getattr(outcome, "error", None) or f"拉取失败：refresh failed for {market_id}"
        forget_markets(data_dir, [market_id])
        write_refresh_status(
            data_dir,
            {
                **read_refresh_status(data_dir),
                "state": "failed",
                "failed_market": market_id,
                "error": err,
                "finished_at_bj": _now_bj(),
            },
        )
        _finish_vol_last(
            data_dir,
            scope="market",
            board=market.board,
            market_id=market_id,
            force=True,
            state="failed",
            started_at_bj=started_at,
            succeeded=[],
            failed=[{"id": market_id, "error": err}],
            skipped=[],
        )
        raise RuntimeError(err)
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    sync_ids = [market_id]
    if market_id == TERM_BASE_ID:
        sync_ids.extend(rebuild_term_caches(data_dir, settings))
    elif market.board == TERM_BOARD:
        sync_ids.append(TERM_BASE_ID)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    remember(data_dir, markets=[market_id])
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )
    _finish_vol_last(
        data_dir,
        scope="market",
        board=market.board,
        market_id=market_id,
        force=True,
        state="done",
        started_at_bj=started_at,
        succeeded=[market_id],
        failed=[],
        skipped=[],
    )
    # 盖章与 refresh_last 写完后再窄 sync，避免远端拿到旧戳
    maybe_auto_sync(
        data_dir,
        relpaths=vol_scope_refresh_relpaths(
            sync_ids,
            include_margin=margin_ran,
            include_brk=brk_ok,
        ),
    )


def run_rebuild_all(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force: bool = False,
) -> None:
    """阿里云路径：不打外网，按日度宇宙 parquet 重建 cache（含日度利率；不含 CN ETF）。"""
    settings = settings or load_settings()
    plan = build_vol_refresh_plan(data_dir, scope="all", force=force, ingest=False)
    execute_vol_refresh_plan(plan, data_dir, settings)


def run_rebuild_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    """阿里云路径：只重建指定市场 cache，并刷新 summary。"""
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    write_refresh_status(
        data_dir,
        _preserve_cancel(
            data_dir,
            {
                **idle_refresh_status(),
                "state": "running",
                "scope": "market",
                "market_id": market_id,
                "page": market.board,
                "item_id": market_id,
                "progress": {"done": 0, "total": 1},
                "started_at_bj": _now_bj(),
            },
        ),
    )
    try:
        raise_if_refresh_cancelled(data_dir)
        cache = rebuild_market_cache(market.id, data_dir, settings)
        write_market_cache(data_dir, cache)
        if market_id == TERM_BASE_ID:
            rebuild_term_caches(data_dir, settings)
    except RefreshCancelled:
        mark_refresh_cancelled(data_dir)
        return
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    remember(data_dir, markets=[market_id])
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )
