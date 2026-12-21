from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .file_state import atomic_write_json, read_json


def make_run_id(now: datetime | None = None) -> str:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return current.strftime("%Y%m%dT%H%M%SZ")


def global_change_log_path(run_id: str, *, root: Path | None = None) -> Path:
    return (
        (root or Path.cwd()).resolve()
        / "data"
        / "archive"
        / "changes"
        / "global"
        / f"{run_id}.json"
    )


def site_change_log_path(site_key: str, run_id: str, *, root: Path | None = None) -> Path:
    return (
        (root or Path.cwd()).resolve()
        / "data"
        / "archive"
        / "changes"
        / "sites"
        / site_key
        / f"{run_id}.json"
    )


def empty_feed_summary() -> dict[str, int]:
    return {
        "feeds_due": 0,
        "feeds_checked": 0,
        "feeds_unchanged": 0,
        "feeds_updated": 0,
        "feeds_failed": 0,
        "episodes_created": 0,
        "episodes_updated": 0,
    }


def empty_dirty() -> dict[str, list[str]]:
    return {"podcasts": [], "episode_json": [], "hugo_pages": [], "charts": []}


def write_global_change_log(
    *,
    run_id: str,
    summary: dict[str, int],
    dirty: dict[str, list[str]],
    checked: list[dict[str, Any]] | None = None,
    errors: list[dict[str, Any]] | None = None,
    root: Path | None = None,
) -> Path:
    payload = {
        "run_id": run_id,
        "scope": "global",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "summary": summary,
        "dirty": {key: sorted(set(values)) for key, values in dirty.items()},
        "checked": checked or [],
        "errors": errors or [],
    }
    path = global_change_log_path(run_id, root=root)
    atomic_write_json(path, payload)
    return path


def latest_global_change_log(*, root: Path | None = None) -> Path | None:
    base = (root or Path.cwd()).resolve() / "data" / "archive" / "changes" / "global"
    if not base.exists():
        return None
    files = sorted(base.glob("*.json"))
    return files[-1] if files else None


def read_latest_global_change(*, root: Path | None = None) -> dict[str, Any]:
    path = latest_global_change_log(root=root)
    if path is None:
        return {}
    data = read_json(path, default={})
    return data if isinstance(data, dict) else {}
