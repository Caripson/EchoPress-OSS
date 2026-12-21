from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .api_export import api_export_state_path, read_api_export_state
from .file_state import atomic_write_json, due_queue_stats, feed_state_path, read_json
from .site_archive import global_podcast_path, site_membership
from .sites import site_key_from_args


@dataclass
class LocalScaleIssue:
    status: str
    name: str
    message: str


@dataclass
class LocalScaleResult:
    site_key: str
    kind: str
    report_path: Path | None = None
    latest_path: Path | None = None
    checks: list[LocalScaleIssue] = field(default_factory=list)
    payload: dict[str, Any] = field(default_factory=dict)

    @property
    def failed(self) -> bool:
        return any(item.status == "FAIL" for item in self.checks)


def _root(root: Path | None = None) -> Path:
    return (root or Path.cwd()).resolve()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _add(result: LocalScaleResult, status: str, name: str, message: str) -> None:
    result.checks.append(LocalScaleIssue(status=status, name=name, message=message))


def local_scale_dir(site_key: str, *, root: Path | None = None) -> Path:
    key = site_key_from_args(site_key)
    return _root(root) / "data" / "state" / "runs" / "local_scale" / key


def local_scale_latest_path(site_key: str, *, root: Path | None = None) -> Path:
    return local_scale_dir(site_key, root=root) / "latest.json"


def _report_files(site_key: str, *, root: Path | None = None) -> list[Path]:
    base = local_scale_dir(site_key, root=root)
    if not base.exists():
        return []
    return sorted(
        path
        for path in base.glob("*.json")
        if path.name != "latest.json" and path.name != "lock.json"
    )


def _count_files(path: Path, pattern: str = "*") -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.rglob(pattern) if item.is_file())


def _sum_size(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def _latest_change_run(root: Path) -> str | None:
    base = root / "data" / "archive" / "changes" / "global"
    if not base.exists():
        return None
    runs = sorted(path.stem for path in base.glob("*.json"))
    return runs[-1] if runs else None


def _api_cursor_run(site_key: str, root: Path) -> str | None:
    if not api_export_state_path(site_key, root=root).exists():
        return None
    state = read_api_export_state(site_key, root=root)
    value = str(state.get("last_exported_global_run_id") or "").strip()
    return value or None


def _global_podcast_files(root: Path) -> list[Path]:
    return sorted((root / "data" / "archive" / "canonical" / "podcasts").glob("*/*.json"))


def _feed_state_files(root: Path) -> list[Path]:
    return sorted((root / "data" / "state" / "feeds" / "global").glob("*/*.json"))


def _generated_content_files(root: Path) -> int:
    content = root / "site" / "content"
    if not content.exists():
        return 0
    return sum(1 for path in content.rglob("*.md") if path.is_file())


def write_local_scale_report(
    site_key: str = "se",
    *,
    root: Path | None = None,
    run_id: str | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
    chart_limit: int = 100,
    genre_limit: int = 100,
    batch_limit: int = 500,
    hugo_build_ok: bool = True,
    hugo_build_seconds: float = 0.0,
) -> LocalScaleResult:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    rid = str(run_id or _run_id())
    started = started_at or _now()
    finished = finished_at or _now()
    base = local_scale_dir(key, root=root_path)
    report_path = base / f"{rid}.json"
    latest_path = local_scale_latest_path(key, root=root_path)

    due_stats = due_queue_stats(root=root_path)
    membership = site_membership(key, root=root_path)
    api_root = root_path / "site" / "static" / "api" / key
    public_root = root_path / "site" / "public"

    payload: dict[str, Any] = {
        "site_key": key,
        "run_id": rid,
        "started_at": started,
        "finished_at": finished,
        "chart_limit": int(chart_limit),
        "genre_limit": int(genre_limit),
        "batch_limit": int(batch_limit),
        "global_podcast_files_count": len(_global_podcast_files(root_path)),
        "site_membership_count": len(membership),
        "feed_state_count": len(_feed_state_files(root_path)),
        "due_rows_total": int(due_stats.get("total_rows") or 0),
        "api_files_count": _count_files(api_root, "episodes.json"),
        "generated_content_files_count": _generated_content_files(root_path),
        "public_files_count": _count_files(public_root),
        "public_size_bytes": _sum_size(public_root),
        "latest_global_changes_run": _latest_change_run(root_path),
        "api_export_cursor_run_id": _api_cursor_run(key, root_path),
        "hugo_build_ok": bool(hugo_build_ok),
        "hugo_build_seconds": float(hugo_build_seconds or 0.0),
        "warnings": [],
    }

    warnings: list[str] = []
    if payload["global_podcast_files_count"] == 0:
        warnings.append("No global podcast canonical files found.")
    if payload["site_membership_count"] == 0:
        warnings.append("No site membership rows found.")
    if payload["feed_state_count"] == 0:
        warnings.append("No global feed_state files found.")
    if payload["api_files_count"] == 0:
        warnings.append("No API episode JSON files found.")
    if not payload["api_export_cursor_run_id"]:
        warnings.append("API export cursor is missing.")
    if not payload["hugo_build_ok"]:
        warnings.append("Hugo build was marked failed.")
    payload["warnings"] = warnings

    previous_latest = read_json(latest_path, default={}) or {}
    previous_count = (
        int(previous_latest.get("run_count") or 0) if isinstance(previous_latest, dict) else 0
    )
    atomic_write_json(report_path, payload)
    latest = {
        "site_key": key,
        "last_run_id": rid,
        "last_completed_at": finished,
        "run_count": previous_count + 1,
        "last_report_path": str(report_path.relative_to(root_path)),
        "next_manual_step": ("Run the same script again after 24h, then run local-scale-compare"),
    }
    atomic_write_json(latest_path, latest)

    result = LocalScaleResult(
        site_key=key,
        kind="report",
        report_path=report_path,
        latest_path=latest_path,
        payload=payload,
    )
    for warning in warnings:
        _add(result, "WARN", "report-warning", warning)
    _add(result, "OK", "report-written", str(report_path))
    _add(result, "OK", "latest-written", str(latest_path))
    return result


def _read_report(path: Path) -> dict[str, Any]:
    data = read_json(path, default={})
    return data if isinstance(data, dict) else {}


def _metric(data: dict[str, Any], key: str) -> float:
    try:
        return float(data.get(key) or 0)
    except Exception:
        return 0.0


def _warn_drop(
    result: LocalScaleResult,
    name: str,
    old: dict[str, Any],
    new: dict[str, Any],
    key: str,
    *,
    ratio: float = 0.8,
) -> None:
    old_value = _metric(old, key)
    new_value = _metric(new, key)
    if old_value > 0 and new_value < old_value * ratio:
        _add(
            result,
            "WARN",
            name,
            f"{key} dropped from {int(old_value)} to {int(new_value)}",
        )


def compare_local_scale_reports(
    site_key: str = "se",
    *,
    root: Path | None = None,
) -> LocalScaleResult:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    result = LocalScaleResult(site_key=key, kind="compare")
    reports = _report_files(key, root=root_path)
    if len(reports) < 2:
        _add(result, "WARN", "report-count", "Need at least two local scale reports to compare.")
        return result

    prev_path, latest_path = reports[-2], reports[-1]
    prev = _read_report(prev_path)
    latest = _read_report(latest_path)
    result.report_path = latest_path
    result.payload = {"previous_report": str(prev_path), "latest_report": str(latest_path)}

    _add(result, "OK", "reports", f"previous={prev_path.name} latest={latest_path.name}")
    if not bool(latest.get("hugo_build_ok", False)):
        _add(result, "FAIL", "hugo-build", "Latest report marks Hugo build as failed.")
    else:
        _add(result, "OK", "hugo-build", "Latest report marks Hugo build as ok.")

    if _metric(latest, "global_podcast_files_count") <= 0:
        _add(result, "FAIL", "global-podcasts", "No global podcast files after run.")
    if _metric(latest, "site_membership_count") <= 0:
        _add(result, "FAIL", "site-membership", "No site membership rows after run.")
    if not latest.get("api_export_cursor_run_id"):
        _add(result, "FAIL", "api-cursor", "API export cursor is missing after seed.")

    for key_name, check_name in [
        ("global_podcast_files_count", "global-podcast-drop"),
        ("site_membership_count", "site-membership-drop"),
        ("feed_state_count", "feed-state-drop"),
        ("api_files_count", "api-files-drop"),
    ]:
        _warn_drop(result, check_name, prev, latest, key_name)

    due_old = _metric(prev, "due_rows_total")
    due_new = _metric(latest, "due_rows_total")
    if due_new > max(due_old * 5, due_old + 10000):
        _add(
            result,
            "WARN",
            "due-growth",
            f"due_rows_total grew from {int(due_old)} to {int(due_new)}",
        )

    content_old = _metric(prev, "generated_content_files_count")
    content_new = _metric(latest, "generated_content_files_count")
    if content_old > 0 and content_new > max(content_old * 5, content_old + 10000):
        _add(
            result,
            "WARN",
            "content-growth",
            f"generated_content_files_count grew from {int(content_old)} to {int(content_new)}",
        )

    files_old = _metric(prev, "public_files_count")
    files_new = _metric(latest, "public_files_count")
    if files_old > 0 and files_new > max(files_old * 5, files_old + 10000):
        _add(
            result,
            "WARN",
            "public-file-growth",
            f"public files grew from {int(files_old)} to {int(files_new)}",
        )

    size_old = _metric(prev, "public_size_bytes")
    size_new = _metric(latest, "public_size_bytes")
    if size_old > 0 and size_new > max(size_old * 5, size_old + 50_000_000):
        _add(
            result,
            "WARN",
            "public-size-growth",
            f"public size grew from {int(size_old)} to {int(size_new)} bytes",
        )

    if not any(item.status in {"FAIL", "WARN"} for item in result.checks):
        _add(result, "OK", "incremental-shape", "Latest run has no obvious scale regressions.")
    return result


def _is_hex_id(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value))


def _scan_normal_drift_for_db(root: Path, result: LocalScaleResult) -> None:
    forbidden = ["-" + "-db", "D" + "B=", "echopress" + ".db", "sql" + "ite"]
    files = [
        "Makefile",
        "test.sh",
        "echopress/cli.py",
        "echopress/charts.py",
        "echopress/feeds.py",
        "echopress/archive.py",
        "echopress/episodes_md.py",
        "echopress/deploy_api.py",
        "echopress/media_health.py",
        "echopress/preflight.py",
        "echopress/state_sync.py",
        "echopress/local_scale.py",
        "scripts/local/se-scale-soak.sh",
        "README.md",
        "docs/archive-datalayer.md",
        "docs/ci-workflows.md",
        "docs/frequent-podcasts.md",
        "docs/podrin-ec2-blueprint.md",
    ]
    leaks: list[str] = []
    for rel in files:
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for marker in forbidden:
            if marker in text:
                leaks.append(f"{rel}:{marker}")
    if leaks:
        _add(result, "FAIL", "normal-drift-db-surface", ", ".join(leaks[:10]))
    else:
        _add(result, "OK", "normal-drift-db-surface", "normal drift surface is clear")


def check_local_scale_invariants(
    site_key: str = "se",
    *,
    root: Path | None = None,
) -> LocalScaleResult:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    result = LocalScaleResult(site_key=key, kind="check")

    by_feed_path = root_path / "data" / "indexes" / "global" / "podcast_by_feed_hash.json"
    by_feed = read_json(by_feed_path, default=None)
    if not isinstance(by_feed, dict):
        _add(result, "WARN", "podcast-by-feed-hash", f"{by_feed_path} is missing")
    else:
        bad = [
            feed_hash
            for feed_hash, uid in by_feed.items()
            if not isinstance(feed_hash, str) or not isinstance(uid, str) or not uid.strip()
        ]
        if bad:
            _add(result, "FAIL", "podcast-by-feed-hash", f"Invalid feed hash rows: {bad[:5]}")
        else:
            _add(result, "OK", "podcast-by-feed-hash", f"{len(by_feed)} feed hashes")

    by_slug_path = root_path / "data" / "indexes" / "sites" / key / "podcast_by_slug.json"
    by_slug = read_json(by_slug_path, default=None)
    if not isinstance(by_slug, dict):
        _add(result, "WARN", "podcast-by-slug", f"{by_slug_path} is missing")
    else:
        duplicate_uid_slugs: dict[str, list[str]] = {}
        invalid_identity_rows: list[str] = []
        for slug, row in by_slug.items():
            if not isinstance(row, dict):
                continue
            uid = str(row.get("podcast_uid") or "").strip()
            if uid:
                duplicate_uid_slugs.setdefault(uid, []).append(str(slug))
                apple_id = str(row.get("apple_collection_id") or "").strip()
                if uid in {str(slug), apple_id} or not _is_hex_id(uid):
                    invalid_identity_rows.append(str(slug))
        duplicate_uid_slugs = {
            uid: slugs for uid, slugs in duplicate_uid_slugs.items() if len(set(slugs)) > 1
        }
        if duplicate_uid_slugs:
            sample = list(duplicate_uid_slugs.items())[:5]
            _add(
                result,
                "WARN",
                "duplicate-site-uids",
                f"Same podcast_uid has multiple slugs: {sample}",
            )
        if invalid_identity_rows:
            _add(
                result,
                "FAIL",
                "global-identity-shape",
                f"Rows look like site_slug/apple id identity: {invalid_identity_rows[:5]}",
            )
        else:
            _add(
                result, "OK", "global-identity-shape", "site_slug/title/apple id are not global ids"
            )
        _add(result, "OK", "podcast-by-slug", f"{len(by_slug)} slugs")

    membership = site_membership(key, root=root_path)
    if not membership:
        _add(result, "WARN", "site-membership", "No site membership rows found.")
    else:
        _add(result, "OK", "site-membership", f"{len(membership)} membership rows")

    feed_state_base = root_path / "data" / "state" / "feeds" / "global"
    feed_state_available = feed_state_base.exists()
    missing_canonical: list[str] = []
    missing_feed_state: list[str] = []
    unresolved_with_feed: list[str] = []
    for row in membership:
        uid = str(row.get("podcast_uid") or "").strip()
        feed_url = str(row.get("feed_url") or "").strip()
        slug = str(row.get("site_slug") or "").strip()
        if not uid:
            if feed_url:
                unresolved_with_feed.append(slug or feed_url)
            continue
        canonical_path = global_podcast_path(uid, root=root_path)
        if not canonical_path.exists():
            missing_canonical.append(slug or uid)
        if feed_url and feed_state_available and not feed_state_path(uid, root=root_path).exists():
            missing_feed_state.append(slug or uid)
    if missing_canonical:
        _add(
            result,
            "FAIL",
            "membership-canonical",
            f"Missing global canonical for {missing_canonical[:10]}",
        )
    elif membership:
        _add(result, "OK", "membership-canonical", "resolved memberships have global canonical")
    if missing_feed_state:
        _add(
            result,
            "FAIL",
            "global-feed-state",
            f"Missing global feed_state for {missing_feed_state[:10]}",
        )
    elif feed_state_available:
        _add(result, "OK", "global-feed-state", "resolved feed states are global")
    else:
        _add(
            result,
            "WARN",
            "global-feed-state",
            "global feed_state directory is missing before bootstrap/ingest",
        )
    if unresolved_with_feed:
        _add(
            result,
            "WARN",
            "unresolved-with-feed",
            f"Unresolved rows with feed_url: {unresolved_with_feed[:10]}",
        )
    else:
        _add(result, "OK", "unresolved", "unresolved rows are accepted")

    forbidden_paths = [
        ("per-site-feed-state", root_path / "data" / "state" / "feeds" / key),
        ("per-site-media-health", root_path / "data" / "state" / "media_health" / key),
        (
            "site-under-global-podcasts",
            root_path / "data" / "archive" / "canonical" / "podcasts" / key,
        ),
    ]
    for name, path in forbidden_paths:
        if path.exists():
            _add(result, "FAIL", name, f"{path} must not exist")
        else:
            _add(result, "OK", name, f"{path} does not exist")

    _scan_normal_drift_for_db(root_path, result)
    legacy_db_module = "echopress" + ".db"
    if legacy_db_module in sys.modules:
        _add(result, "FAIL", "cli-import-db", "legacy database module is loaded")
    else:
        _add(result, "OK", "cli-import-db", "legacy database module is not loaded")

    if not result.failed:
        _add(result, "OK", "local-scale-check", "No blocking local scale invariant failures.")
    return result


def print_local_scale_result(result: LocalScaleResult) -> None:
    prefix = f"[local-scale] {result.kind} site={result.site_key}"
    if result.report_path:
        print(f"{prefix} report={result.report_path}")
    else:
        print(prefix)
    for item in result.checks:
        print(f"[local-scale] {item.status} {item.name}: {item.message}")
    counts = {"OK": 0, "WARN": 0, "FAIL": 0}
    for item in result.checks:
        counts[item.status] = counts.get(item.status, 0) + 1
    print(
        "[local-scale] summary "
        f"ok={counts.get('OK', 0)} warn={counts.get('WARN', 0)} fail={counts.get('FAIL', 0)}"
    )
