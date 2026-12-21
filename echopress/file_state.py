from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .identity import shard_for_id


def _root(root: Path | None = None) -> Path:
    return (root or Path.cwd()).resolve()


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_name = tmp.name
            json.dump(data, tmp, ensure_ascii=False, indent=2, sort_keys=True)
            tmp.write("\n")
        Path(tmp_name).replace(path)
    finally:
        if tmp_name:
            tmp_path = Path(tmp_name)
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_name = tmp.name
            tmp.write(text)
        Path(tmp_name).replace(path)
    finally:
        if tmp_name:
            tmp_path = Path(tmp_name)
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except Exception:
        return default


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def feed_state_path(podcast_uid: str, *, root: Path | None = None) -> Path:
    return (
        _root(root)
        / "data"
        / "state"
        / "feeds"
        / "global"
        / shard_for_id(podcast_uid)
        / f"{podcast_uid}.json"
    )


def feed_cache_path(podcast_uid: str, *, root: Path | None = None) -> Path:
    return (
        _root(root)
        / "data"
        / "state"
        / "feeds"
        / "global"
        / shard_for_id(podcast_uid)
        / f"{podcast_uid}.xml"
    )


def read_feed_state(podcast_uid: str, *, root: Path | None = None) -> dict[str, Any]:
    data = read_json(feed_state_path(podcast_uid, root=root), default={})
    return data if isinstance(data, dict) else {}


def write_feed_state(podcast_uid: str, state: dict[str, Any], *, root: Path | None = None) -> Path:
    path = feed_state_path(podcast_uid, root=root)
    payload = dict(state)
    payload.setdefault("podcast_uid", podcast_uid)
    payload.setdefault("schema_version", 1)
    atomic_write_json(path, payload)
    return path


def due_queue_path(when: datetime, shard: str = "all", *, root: Path | None = None) -> Path:
    when = when.astimezone(timezone.utc)
    return (
        _root(root)
        / "data"
        / "state"
        / "due"
        / "global"
        / when.strftime("%Y")
        / when.strftime("%m")
        / when.strftime("%d")
        / when.strftime("%H")
        / f"{shard}.jsonl"
    )


def due_queue_base(*, root: Path | None = None) -> Path:
    return _root(root) / "data" / "state" / "due" / "global"


def append_due(
    podcast_uid: str,
    due_at: datetime,
    *,
    priority: int = 100,
    root: Path | None = None,
) -> Path:
    path = due_queue_path(due_at, shard_for_id(podcast_uid), root=root)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "podcast_uid": podcast_uid,
        "due_at": due_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "priority": int(priority),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def _due_file_hour(path: Path, base: Path) -> datetime | None:
    try:
        return datetime.strptime("/".join(path.relative_to(base).parts[:4]), "%Y/%m/%d/%H").replace(
            tzinfo=timezone.utc
        )
    except Exception:
        return None


def _iter_due_file_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        try:
            row = json.loads(line)
        except Exception:
            rows.append({"_line": line, "_line_number": line_number, "_invalid": True})
            continue
        if isinstance(row, dict):
            row["_line"] = line
            row["_line_number"] = line_number
            rows.append(row)
    return rows


def due_queue_latest_by_uid(*, root: Path | None = None) -> dict[str, datetime]:
    base = due_queue_base(root=root)
    latest: dict[str, datetime] = {}
    if not base.exists():
        return latest
    for path in sorted(base.rglob("*.jsonl")):
        for row in _iter_due_file_rows(path):
            uid = str(row.get("podcast_uid") or "").strip()
            due_dt = parse_datetime(str(row.get("due_at") or ""))
            if not uid or due_dt is None:
                continue
            old = latest.get(uid)
            if old is None or due_dt > old:
                latest[uid] = due_dt
    return latest


def _is_stale_due_row(row: dict[str, Any], *, root: Path | None = None) -> bool:
    uid = str(row.get("podcast_uid") or "").strip()
    due_dt = parse_datetime(str(row.get("due_at") or ""))
    if not uid or due_dt is None:
        return False
    next_check = parse_datetime(str(read_feed_state(uid, root=root).get("next_check_at") or ""))
    return bool(next_check is not None and due_dt < next_check)


def due_queue_stats(
    *,
    now: datetime | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    base = due_queue_base(root=root)
    stats: dict[str, Any] = {
        "total_rows": 0,
        "due_rows": 0,
        "unique_podcast_uids": 0,
        "stale_rows": 0,
        "files": 0,
        "first_bucket": None,
        "last_bucket": None,
        "top_buckets": [],
    }
    if not base.exists():
        return stats
    unique: set[str] = set()
    buckets: dict[str, int] = {}
    for path in sorted(base.rglob("*.jsonl")):
        hour = _due_file_hour(path, base)
        if hour is None:
            continue
        bucket = "/".join(path.relative_to(base).parts[:4])
        buckets[bucket] = 0
        stats["files"] += 1
        if stats["first_bucket"] is None or bucket < str(stats["first_bucket"]):
            stats["first_bucket"] = bucket
        if stats["last_bucket"] is None or bucket > str(stats["last_bucket"]):
            stats["last_bucket"] = bucket
        for row in _iter_due_file_rows(path):
            if row.get("_invalid"):
                continue
            stats["total_rows"] += 1
            buckets[bucket] += 1
            uid = str(row.get("podcast_uid") or "").strip()
            if uid:
                unique.add(uid)
            due_dt = parse_datetime(str(row.get("due_at") or ""))
            if due_dt is not None and due_dt <= current:
                stats["due_rows"] += 1
            if _is_stale_due_row(row, root=root):
                stats["stale_rows"] += 1
    stats["unique_podcast_uids"] = len(unique)
    stats["top_buckets"] = [
        {"bucket": bucket, "rows": count}
        for bucket, count in sorted(buckets.items(), key=lambda item: (-item[1], item[0]))[:10]
    ]
    return stats


def compact_due_queue(
    *,
    before: datetime | None = None,
    root: Path | None = None,
    dry_run: bool = False,
    delete_empty_files: bool = False,
) -> dict[str, Any]:
    cutoff = (before or datetime.now(timezone.utc)).astimezone(timezone.utc)
    base = due_queue_base(root=root)
    result: dict[str, Any] = {
        "dry_run": bool(dry_run),
        "before": cutoff.isoformat().replace("+00:00", "Z"),
        "files_scanned": 0,
        "files_changed": 0,
        "files_removed": 0,
        "files_emptied": 0,
        "rows_removed": 0,
        "paths_changed": [],
        "delete_empty_files": bool(delete_empty_files),
    }
    if not base.exists():
        return result
    for path in sorted(base.rglob("*.jsonl")):
        hour = _due_file_hour(path, base)
        if hour is None or hour >= cutoff:
            continue
        result["files_scanned"] += 1
        rows = _iter_due_file_rows(path)
        kept_lines: list[str] = []
        removed = 0
        for row in rows:
            line = str(row.get("_line") or "")
            if row.get("_invalid"):
                kept_lines.append(line)
                continue
            if _is_stale_due_row(row, root=root):
                removed += 1
                continue
            kept_lines.append(line)
        if not removed:
            continue
        result["files_changed"] += 1
        result["rows_removed"] += removed
        result["paths_changed"].append(str(path))
        if dry_run:
            continue
        if kept_lines:
            _atomic_write_text(path, "\n".join(kept_lines) + "\n")
        elif delete_empty_files:
            path.unlink()
            result["files_removed"] += 1
        else:
            _atomic_write_text(path, "")
            result["files_emptied"] += 1
    return result


def append_due_queue(
    podcast_uid: str,
    due_at: datetime,
    *,
    priority: int = 100,
    root: Path | None = None,
) -> Path:
    return append_due(podcast_uid, due_at, priority=priority, root=root)


def iter_due(
    *,
    now: datetime | None = None,
    root: Path | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    if limit is not None and limit <= 0:
        return []
    cutoff = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    base = due_queue_base(root=root)
    if not base.exists():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(base.rglob("*.jsonl")):
        hour = _due_file_hour(path, base)
        if hour is None:
            continue
        if hour > cutoff:
            continue
        for row in _iter_due_file_rows(path):
            if row.get("_invalid"):
                continue
            podcast_uid = str(row.get("podcast_uid") or "").strip()
            if not podcast_uid:
                continue
            due_dt = parse_datetime(str(row.get("due_at") or ""))
            if due_dt is None or due_dt > cutoff:
                continue
            row["podcast_uid"] = podcast_uid
            row["due_at"] = due_dt.isoformat().replace("+00:00", "Z")
            row["priority"] = int(row.get("priority") or 0)
            rows.append(row)

    rows.sort(key=lambda row: (-int(row.get("priority") or 0), str(row.get("due_at") or "")))
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        podcast_uid = str(row.get("podcast_uid") or "")
        if podcast_uid in seen:
            continue
        state = read_feed_state(podcast_uid, root=root)
        next_check = parse_datetime(str(state.get("next_check_at") or ""))
        due_dt = parse_datetime(str(row.get("due_at") or ""))
        if next_check is not None:
            if next_check > cutoff:
                continue
            if due_dt is not None and due_dt < next_check:
                continue
        seen.add(podcast_uid)
        row["feed_state"] = state
        selected.append(row)
        if limit is not None and len(selected) >= limit:
            break
    return selected


def iter_due_queue(
    *,
    now: datetime | None = None,
    root: Path | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    return iter_due(now=now, root=root, limit=limit)
