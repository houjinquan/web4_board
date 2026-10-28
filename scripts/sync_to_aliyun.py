"""把本机 cache/parquet 和有改动的源码同步到阿里云。"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from config import PROJECT_ROOT

logger = logging.getLogger(__name__)

EXCLUDE_SUFFIXES = {".tmp", ".pyc"}
EXCLUDE_NAMES = {"__pycache__"}
CODE_DIRS = ("api", "config", "ingest", "jobs", "metrics", "storage", "scripts", "web")
CODE_FILES = ("requirements.txt", "README.md")
DEFAULT_HOST = "aliyun"
DEFAULT_REMOTE_ROOT = "/opt/projects/web4_board"
CODE_SIG_NAME = ".code_sync_sig"
SSH_RETRIES = 3
SSH_RETRY_BASE_DELAY_SEC = 2.0


def iter_sync_relpaths(data_dir: Path) -> list[str]:
    """待同步的 cache/parquet 相对路径；排除 sqlite 与临时文件。"""
    rels: list[str] = []
    for folder in ("cache", "parquet"):
        root = data_dir / folder
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix in EXCLUDE_SUFFIXES:
                continue
            if any(part in EXCLUDE_NAMES for part in path.parts):
                continue
            if path.name == "auth.sqlite" or path.suffix == ".sqlite":
                continue
            if path.name in {"refresh_status.json", "macro_refresh_status.json"}:
                continue
            rels.append(path.relative_to(data_dir).as_posix())
    return sorted(rels)


def iter_code_relpaths(project_root: Path) -> list[str]:
    """参与哈希的源码路径（变更才 scp 并重启 API）。"""
    rels: list[str] = []
    for name in CODE_DIRS:
        folder = project_root / name
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix in EXCLUDE_SUFFIXES:
                continue
            if any(part in EXCLUDE_NAMES for part in path.parts):
                continue
            rels.append(path.relative_to(project_root).as_posix())
    for name in CODE_FILES:
        if (project_root / name).is_file():
            rels.append(name)
    return sorted(rels)


def code_signature(project_root: Path) -> str:
    """源码内容 SHA-256，与 data/.code_sync_sig 比较是否需要上传。"""
    digest = hashlib.sha256()
    for rel in iter_code_relpaths(project_root):
        payload = (project_root / rel).read_bytes()
        digest.update(rel.encode("utf-8"))
        digest.update(str(len(payload)).encode("ascii"))
        digest.update(payload)
    return digest.hexdigest()


def _run(cmd: list[str], *, retries: int = SSH_RETRIES) -> None:
    """跑 ssh/scp/rsync；连接类失败时有限次退避重试。"""
    last: BaseException | None = None
    for attempt in range(1, retries + 1):
        try:
            subprocess.run(cmd, check=True)
            return
        except subprocess.CalledProcessError as exc:
            last = exc
            if attempt >= retries:
                break
            delay = SSH_RETRY_BASE_DELAY_SEC * attempt
            logger.warning(
                "sync command failed (attempt %s/%s), retry in %.1fs: %s",
                attempt,
                retries,
                delay,
                cmd,
            )
            time.sleep(delay)
    assert last is not None
    raise last


def auto_sync_enabled() -> bool:
    """阿里云 ingest=0 时关闭；也可设 WEB4_BOARD_AUTO_SYNC=0 只刷新不同步。"""
    if os.environ.get("WEB4_BOARD_REFRESH_INGEST", "1") == "0":
        return False
    return os.environ.get("WEB4_BOARD_AUTO_SYNC", "1") != "0"


def _prune_remote_data_excludes(host: str, remote_data: str) -> None:
    """scp -r 可能带上 status/sqlite/tmp；上传后在远端删掉，与 iter_sync_relpaths 一致。"""
    cache = f"{remote_data}/cache"
    parquet = f"{remote_data}/parquet"
    script = (
        f"rm -f {cache}/refresh_status.json {cache}/macro_refresh_status.json; "
        f"find {cache} {parquet} "
        f"\\( -name '*.sqlite' -o -name '*.tmp' -o -name '*.pyc' \\) -type f -delete 2>/dev/null || true; "
        f"find {cache} {parquet} -type d -name '__pycache__' -prune -exec rm -rf {{}} + 2>/dev/null || true; "
        f"true"
    )
    _run(["ssh", host, script])


def market_refresh_relpaths(market_id: str, *, include_margin: bool = False) -> list[str]:
    """单市场刷成功后待上传的显式清单（相对 data_dir）。"""
    rels = [
        f"parquet/{market_id}.parquet",
        f"cache/markets/{market_id}.json",
        "cache/summary.json",
        "cache/refresh_stamps.json",
        "cache/refresh_last.json",
    ]
    if include_margin:
        rels.append("parquet/cn_margin_buy_to_turnover.parquet")
    return rels


def sync_relpaths(
    data_dir: Path,
    relpaths: list[str],
    host: str,
    remote_root: str,
) -> None:
    """只上传列出的相对路径；跳过缺失文件。rsync 有则逐文件，否则 scp。"""
    remote_data = f"{remote_root.rstrip('/')}/data"
    existing = [
        rel.replace("\\", "/")
        for rel in relpaths
        if (data_dir / rel).is_file()
    ]
    if not existing:
        raise SystemExit("nothing to sync")

    parents = sorted({f"{remote_data}/{Path(rel).parent.as_posix()}" for rel in existing})
    mkdir = " && ".join(f"mkdir -p {p}" for p in parents)
    _run(["ssh", host, mkdir])

    rsync = shutil.which("rsync")
    for rel in existing:
        local = data_dir / rel
        remote = f"{host}:{remote_data}/{rel}"
        if rsync:
            _run([rsync, "-av", str(local), remote])
        else:
            _run(["scp", str(local), remote])


def sync_directories(
    data_dir: Path,
    host: str,
    remote_root: str,
) -> None:
    """rsync 优先；否则整目录 scp -r cache 与 parquet（避免逐文件反复建连）。"""
    rels = iter_sync_relpaths(data_dir)
    if not rels:
        raise SystemExit("nothing to sync")
    remote_data = f"{remote_root.rstrip('/')}/data"
    folders = [name for name in ("cache", "parquet") if (data_dir / name).exists()]
    mkdir = " && ".join(f"mkdir -p {remote_data}/{name}" for name in folders)
    _run(["ssh", host, mkdir])

    rsync = shutil.which("rsync")
    if rsync:
        for folder in folders:
            local = data_dir / folder
            _run(
                [
                    rsync,
                    "-av",
                    "--exclude",
                    "*.tmp",
                    "--exclude",
                    "__pycache__",
                    "--exclude",
                    "*.sqlite",
                    "--exclude",
                    "refresh_status.json",
                    "--exclude",
                    "macro_refresh_status.json",
                    f"{local}/",
                    f"{host}:{remote_data}/{folder}/",
                ]
            )
        return

    for folder in folders:
        local = data_dir / folder
        _run(["scp", "-r", str(local), f"{host}:{remote_data}/"])
    _prune_remote_data_excludes(host, remote_data)


def _upload_code(project_root: Path, host: str, remote_root: str) -> None:
    """上传 api/config/ingest 等源码目录与 README、requirements。"""
    remote = remote_root.rstrip("/")
    rsync = shutil.which("rsync")
    if rsync:
        for name in CODE_DIRS:
            local = project_root / name
            if not local.exists():
                continue
            _run(
                [
                    rsync,
                    "-av",
                    "--exclude",
                    "*.pyc",
                    "--exclude",
                    "__pycache__",
                    f"{local}/",
                    f"{host}:{remote}/{name}/",
                ]
            )
        for name in CODE_FILES:
            local = project_root / name
            if local.is_file():
                _run(["scp", str(local), f"{host}:{remote}/{name}"])
        return
    for name in CODE_DIRS:
        local = project_root / name
        if local.exists():
            _run(["scp", "-r", str(local), f"{host}:{remote}/"])
    for name in CODE_FILES:
        local = project_root / name
        if local.is_file():
            _run(["scp", str(local), f"{host}:{remote}/{name}"])


def sync_code_if_changed(
    project_root: Path,
    host: str,
    remote_root: str,
) -> bool:
    """哈希未变返回 False；变了则上传并返回 True（调用方再重启服务）。"""
    sig = code_signature(project_root)
    stamp = project_root / "data" / CODE_SIG_NAME
    previous = stamp.read_text(encoding="utf-8").strip() if stamp.exists() else ""
    if sig == previous:
        return False
    _upload_code(project_root, host, remote_root)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(sig, encoding="utf-8")
    return True


def restart_remote_api(host: str) -> None:
    """ssh 重启 web4-board-api。"""
    _run(["ssh", host, "systemctl restart web4-board-api"])


def sync_all(
    data_dir: Path,
    host: str = DEFAULT_HOST,
    remote_root: str = DEFAULT_REMOTE_ROOT,
    project_root: Path | None = None,
) -> dict[str, bool]:
    """先同步数据，源码有变更再重启远程 API。不同步 auth.sqlite。"""
    root = project_root or PROJECT_ROOT
    data_synced = False
    try:
        sync_directories(data_dir, host, remote_root)
        data_synced = True
    except SystemExit:
        logger.warning("no cache/parquet to sync")
    code_changed = sync_code_if_changed(root, host, remote_root)
    if code_changed:
        restart_remote_api(host)
    return {"data_synced": data_synced, "code_restarted": code_changed}


def maybe_auto_sync(
    data_dir: Path | None = None,
    host: str = DEFAULT_HOST,
    remote_root: str = DEFAULT_REMOTE_ROOT,
    project_root: Path | None = None,
    relpaths: list[str] | None = None,
) -> dict[str, bool]:
    """刷新成功后的钩子；开关关闭或失败只打日志，不抛给调用方。

    relpaths 非空：只上传这些文件，且不做源码同步/重启（单市场窄 sync）。
    """
    if not auto_sync_enabled():
        return {"skipped": True, "data_synced": False, "code_restarted": False}
    root = project_root or PROJECT_ROOT
    target = data_dir if data_dir is not None else root / "data"
    try:
        if relpaths is not None:
            data_synced = False
            try:
                sync_relpaths(target, relpaths, host, remote_root)
                data_synced = True
            except SystemExit:
                logger.warning("no listed paths to sync")
            result = {
                "skipped": False,
                "data_synced": data_synced,
                "code_restarted": False,
                "narrow": True,
            }
            logger.info("auto sync complete (narrow): %s", result)
            return result
        result = sync_all(target, host=host, remote_root=remote_root, project_root=root)
        result["skipped"] = False
        logger.info("auto sync complete: %s", result)
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("auto sync failed: %s", exc)
        return {"skipped": False, "data_synced": False, "code_restarted": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Sync web4_board cache, parquet, and code to Aliyun."
    )
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--remote-root", default=DEFAULT_REMOTE_ROOT)
    parser.add_argument(
        "--data-dir",
        default=str(PROJECT_ROOT / "data"),
        help="Local data directory",
    )
    args = parser.parse_args(argv)
    result = sync_all(Path(args.data_dir), args.host, args.remote_root)
    print(f"sync complete {result}")


if __name__ == "__main__":
    main(sys.argv[1:])
