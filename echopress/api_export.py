from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .changes import read_latest_global_change
from .file_state import atomic_write_json, read_json
from .locale import get_locale
from .site_archive import (
    global_episodes_dir,
    record_feed_payload,
    site_membership,
    sync_legacy_canonical_to_new_archive,
)
from .sites import site_key_from_args
from .sites import load_site
from .utils import ascii_slug

ACTIVE_MANIFEST_STATUSES = {"pending", "noop"}
FINAL_MANIFEST_STATUSES = {"committed", "aborted"}


@dataclass
class ApiExportResult:
    site_key: str
    podcasts: int = 0
    paths: list[Path] = field(default_factory=list)
    exported_podcast_uids: list[str] = field(default_factory=list)
    exported_run_ids: list[str] = field(default_factory=list)
    state_path: Path | None = None
    manifest_path: Path | None = None
    message: str | None = None


def export_api(site_key: str = "se", *, root: Path | None = None) -> ApiExportResult:
    return export_api_for_podcasts(site_key=site_key, all_podcasts=True, root=root)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def api_export_state_path(site_key: str, *, root: Path | None = None) -> Path:
    key = site_key_from_args(site_key)
    return (
        (root or Path.cwd()).resolve()
        / "data"
        / "state"
        / "runs"
        / "sites"
        / key
        / "api_export.json"
    )


def api_export_pending_manifest_path(site_key: str, *, root: Path | None = None) -> Path:
    key = site_key_from_args(site_key)
    return (
        (root or Path.cwd()).resolve()
        / "data"
        / "state"
        / "runs"
        / "sites"
        / key
        / "api_export_pending.json"
    )


def api_export_manifest_archive_dir(site_key: str, *, root: Path | None = None) -> Path:
    key = site_key_from_args(site_key)
    return (
        (root or Path.cwd()).resolve() / "data" / "state" / "runs" / "sites" / key / "api_exports"
    )


def read_api_export_state(site_key: str, *, root: Path | None = None) -> dict[str, Any]:
    key = site_key_from_args(site_key)
    data = read_json(api_export_state_path(key, root=root), default={})
    if not isinstance(data, dict):
        data = {}
    data.setdefault("site_key", key)
    data.setdefault("exported_run_ids", [])
    data.setdefault("last_exported_podcast_uids", [])
    return data


def api_export_state_exists(site_key: str, *, root: Path | None = None) -> bool:
    return api_export_state_path(site_key, root=root).exists()


def write_api_export_state(
    site_key: str, state: dict[str, Any], *, root: Path | None = None
) -> Path:
    key = site_key_from_args(site_key)
    payload = dict(state)
    payload["site_key"] = key
    payload.setdefault("exported_run_ids", [])
    payload.setdefault("last_exported_podcast_uids", [])
    payload["updated_at"] = _now()
    path = api_export_state_path(key, root=root)
    atomic_write_json(path, payload)
    return path


def read_api_export_manifest(site_key: str, *, root: Path | None = None) -> dict[str, Any]:
    data = read_json(api_export_pending_manifest_path(site_key, root=root), default={})
    return data if isinstance(data, dict) else {}


def api_export_manifest_status(manifest: dict[str, Any]) -> str:
    return str(manifest.get("status") or "pending").strip().lower()


def api_export_manifest_is_active(manifest: dict[str, Any]) -> bool:
    return api_export_manifest_status(manifest) in ACTIVE_MANIFEST_STATUSES


def write_api_export_manifest(
    site_key: str,
    manifest: dict[str, Any],
    *,
    root: Path | None = None,
) -> Path:
    key = site_key_from_args(site_key)
    payload = dict(manifest)
    payload["site_key"] = key
    payload.setdefault("version", 1)
    payload.setdefault("files", [])
    payload.setdefault("status", "pending")
    path = api_export_pending_manifest_path(key, root=root)
    atomic_write_json(path, payload)
    return path


def _finalize_api_export_manifest(
    site_key: str,
    manifest: dict[str, Any],
    *,
    status: str,
    root: Path | None = None,
) -> Path:
    key = site_key_from_args(site_key)
    export_run_id = str(manifest.get("export_run_id") or _export_run_id()).strip()
    suffix = "json" if status == "committed" else f"{status}.json"
    path = api_export_manifest_archive_dir(key, root=root) / f"{export_run_id}.{suffix}"
    payload = dict(manifest)
    payload["status"] = status
    payload[f"{status}_at"] = _now()
    pending = write_api_export_manifest(key, payload, root=root)
    atomic_write_json(path, payload)
    return pending


def _all_global_changes(*, root: Path | None = None) -> list[dict[str, Any]]:
    base = (root or Path.cwd()).resolve() / "data" / "archive" / "changes" / "global"
    if not base.exists():
        return []
    return [
        run
        for run in (_read_global_change(path) for path in sorted(base.glob("*.json")))
        if str(run.get("run_id") or "").strip()
    ]


def _read_global_change(path: Path) -> dict[str, Any]:
    data = read_json(path, default={})
    if not isinstance(data, dict):
        return {}
    data.setdefault("run_id", path.stem)
    return data


def _export_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def list_global_changes_since(
    site_key: str,
    export_state: dict[str, Any] | None = None,
    *,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    _ = site_key_from_args(site_key)
    root_path = (root or Path.cwd()).resolve()
    state = (
        export_state
        if export_state is not None
        else read_api_export_state(site_key, root=root_path)
    )
    runs = _all_global_changes(root=root_path)
    if not runs:
        return []

    exported = {str(run_id) for run_id in (state.get("exported_run_ids", []) or [])}
    last = str(state.get("last_exported_global_run_id") or "").strip()

    selected: list[dict[str, Any]] = []
    for run in runs:
        run_id = str(run.get("run_id") or "")
        if run_id in exported:
            continue
        if last and run_id <= last:
            continue
        selected.append(run)
    return selected


def _ensure_site_membership(site_key: str, *, root: Path) -> list[dict[str, Any]]:
    rows = site_membership(site_key, root=root)
    if not rows:
        sync_legacy_canonical_to_new_archive(site_key, root=root)
        rows = site_membership(site_key, root=root)
    return rows


def collect_dirty_episode_json_for_site(
    site_key: str,
    changes_runs: list[dict[str, Any]],
    *,
    root: Path | None = None,
) -> list[str]:
    root_path = (root or Path.cwd()).resolve()
    membership = _ensure_site_membership(site_key, root=root_path)
    site_uids = {
        str(row.get("podcast_uid") or "").strip()
        for row in membership
        if str(row.get("podcast_uid") or "").strip()
    }
    selected: list[str] = []
    seen: set[str] = set()
    for run in changes_runs:
        dirty = run.get("dirty", {}) if isinstance(run, dict) else {}
        episode_json = dirty.get("episode_json", []) if isinstance(dirty, dict) else []
        for uid_value in episode_json or []:
            uid = str(uid_value or "").strip()
            if not uid or uid in seen or uid not in site_uids:
                continue
            seen.add(uid)
            selected.append(uid)
    return selected


def _plain_text(value: Any) -> str:
    text = re.sub(r"<[^>]+>", " ", str(value or ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _episode_slug(ep: dict[str, Any]) -> str:
    slug = (
        str(ep.get("slug") or "").strip()
        or ascii_slug(str(ep.get("title") or ""))
        or ascii_slug(str(ep.get("guid") or ""))
    )
    if slug and len(slug) > 100:
        guid = str(ep.get("guid") or "")
        suffix = hashlib.md5(guid.encode("utf-8")).hexdigest()[:8] if guid else ""
        slug = slug[:100].rstrip("-") + (f"-{suffix}" if suffix else "")
    return slug or "episode"


def _episode_id(ep: dict[str, Any]) -> str:
    explicit = str(ep.get("id") or ep.get("slug") or "").strip()
    if explicit:
        return explicit
    source = (
        str(ep.get("guid") or "").strip()
        or str(ep.get("link") or "").strip()
        or str(ep.get("audio_url") or "").strip()
        or f"{ep.get('title') or ''}|{ep.get('pub_date') or ep.get('published_at') or ''}"
    )
    return hashlib.sha1(source.encode("utf-8")).hexdigest()


def _episode_page_url(
    row: dict[str, Any],
    ep: dict[str, Any],
    *,
    site_key: str,
    root: Path,
) -> str | None:
    apple_id = str(row.get("apple_collection_id") or "").strip()
    pod_slug = str(row.get("pod_slug") or "").strip()
    if not pod_slug:
        pod_slug = ascii_slug(str(row.get("title") or "")) or "pod"
    if not apple_id:
        return None
    ep_slug = _episode_slug(ep)
    suffix = get_locale(site_key).content_suffix
    content_path = (
        root / "site" / "content" / apple_id / pod_slug / "episodes" / f"{ep_slug}{suffix}"
    )
    if not content_path.exists():
        return None
    return f"/{apple_id}/{pod_slug}/episodes/{ep_slug}/"


def _normalize_episode(
    ep: dict[str, Any],
    *,
    row: dict[str, Any],
    latest: dict[str, Any],
    site_key: str,
    root: Path,
) -> dict[str, Any]:
    published_at = str(ep.get("published_at") or ep.get("pub_date") or "").strip() or None
    return {
        "id": _episode_id(ep),
        "guid": str(ep.get("guid") or "").strip() or None,
        "title": str(ep.get("title") or "Untitled"),
        "description": _plain_text(ep.get("description")),
        "published_at": published_at,
        "duration": ep.get("duration"),
        "audio_url": ep.get("audio_url"),
        "page_url": _episode_page_url(row, ep, site_key=site_key, root=root),
        "image": ep.get("image") or latest.get("image"),
    }


def _manifest_file(
    *,
    root: Path,
    site_key: str,
    site_slug: str,
    path: Path,
) -> dict[str, Any]:
    rel = path.relative_to(root).as_posix()
    site = load_site(site_key, root=root)
    api_prefix = site.api_s3_prefix
    return {
        "local_path": rel,
        "s3_key": f"{api_prefix}podcasts/{site_slug}/episodes.json",
        "content_type": "application/json",
        "cache_control": site.api_cache_control or "public,max-age=60",
    }


def _write_dirty_manifest(
    *,
    site_key: str,
    root: Path,
    change_runs: list[dict[str, Any]],
    result: ApiExportResult,
    files: list[dict[str, Any]],
) -> Path:
    deduped_files = {str(item.get("s3_key") or ""): item for item in files if item.get("s3_key")}
    run_ids = sorted({str(run.get("run_id") or "") for run in change_runs if run.get("run_id")})
    manifest = {
        "version": 1,
        "site_key": site_key,
        "mode": "dirty",
        "status": "pending",
        "export_run_id": _export_run_id(),
        "created_at": _now(),
        "changes_run_ids": run_ids,
        "podcast_uids": sorted(set(result.exported_podcast_uids)),
        "files": [deduped_files[key] for key in sorted(deduped_files)],
    }
    path = write_api_export_manifest(site_key, manifest, root=root)
    result.exported_run_ids = run_ids
    result.manifest_path = path
    if not manifest["files"]:
        result.message = "no dirty API files staged"
    return path


def commit_api_export(site_key: str = "se", *, root: Path | None = None) -> ApiExportResult:
    root_path = (root or Path.cwd()).resolve()
    key = site_key_from_args(site_key)
    manifest = read_api_export_manifest(key, root=root_path)
    result = ApiExportResult(site_key=key)
    if not manifest:
        result.message = "no pending API export manifest"
        return result
    status = api_export_manifest_status(manifest)
    if status not in ACTIVE_MANIFEST_STATUSES:
        result.manifest_path = api_export_pending_manifest_path(key, root=root_path)
        result.message = f"no active pending API export manifest (status={status})"
        return result
    run_ids = sorted(str(run_id) for run_id in (manifest.get("changes_run_ids", []) or []))
    podcast_uids = sorted(str(uid) for uid in (manifest.get("podcast_uids", []) or []))
    previous = read_api_export_state(key, root=root_path)
    exported_run_ids = sorted(
        {str(run_id) for run_id in (previous.get("exported_run_ids", []) or [])} | set(run_ids)
    )[-200:]
    state_path = write_api_export_state(
        key,
        {
            **previous,
            "last_successful_export_at": _now(),
            "last_exported_global_run_id": (
                run_ids[-1] if run_ids else previous.get("last_exported_global_run_id")
            ),
            "exported_run_ids": exported_run_ids,
            "last_exported_podcast_uids": podcast_uids,
        },
        root=root_path,
    )
    result.state_path = state_path
    result.exported_run_ids = run_ids
    result.exported_podcast_uids = podcast_uids
    result.podcasts = len(podcast_uids)
    result.manifest_path = _finalize_api_export_manifest(
        key, manifest, status="committed", root=root_path
    )
    return result


def abort_api_export(site_key: str = "se", *, root: Path | None = None) -> ApiExportResult:
    root_path = (root or Path.cwd()).resolve()
    key = site_key_from_args(site_key)
    manifest = read_api_export_manifest(key, root=root_path)
    result = ApiExportResult(site_key=key)
    if not manifest:
        result.message = "no pending API export manifest"
        return result
    status = api_export_manifest_status(manifest)
    if status not in ACTIVE_MANIFEST_STATUSES:
        result.manifest_path = api_export_pending_manifest_path(key, root=root_path)
        result.message = f"no active pending API export manifest (status={status})"
        return result
    result.exported_run_ids = sorted(
        str(run_id) for run_id in (manifest.get("changes_run_ids", []) or [])
    )
    result.exported_podcast_uids = sorted(
        str(uid) for uid in (manifest.get("podcast_uids", []) or [])
    )
    result.manifest_path = _finalize_api_export_manifest(
        key, manifest, status="aborted", root=root_path
    )
    return result


def export_api_for_podcasts(
    site_key: str = "se",
    *,
    dirty_from: str | None = None,
    dirty_since_last_success: bool = False,
    seed: bool = False,
    stage: bool = False,
    podcast_uids: list[str] | None = None,
    all_podcasts: bool = False,
    root: Path | None = None,
) -> ApiExportResult:
    root_path = (root or Path.cwd()).resolve()
    key = site_key_from_args(site_key)
    membership_rows = _ensure_site_membership(key, root=root_path)

    result = ApiExportResult(site_key=key)
    out_root = root_path / "site" / "static" / "api" / key / "podcasts"
    index_rows: list[dict[str, Any]] = []
    requested = {str(uid) for uid in (podcast_uids or []) if str(uid).strip()}
    change_runs: list[dict[str, Any]] = []
    export_state: dict[str, Any] | None = None
    manifest_files: list[dict[str, Any]] = []
    if dirty_since_last_success:
        if not api_export_state_exists(key, root=root_path):
            result.message = "no API export cursor found; run make api-export-seed SITE=se first"
            return result
        export_state = read_api_export_state(key, root=root_path)
        change_runs = list_global_changes_since(key, export_state, root=root_path)
        requested.update(collect_dirty_episode_json_for_site(key, change_runs, root=root_path))
    if dirty_from == "latest":
        latest_change = read_latest_global_change(root=root_path)
        if latest_change:
            requested.update(
                collect_dirty_episode_json_for_site(key, [latest_change], root=root_path)
            )
    select_all = all_podcasts or seed
    rows = []
    for row in membership_rows:
        if not isinstance(row, dict):
            continue
        podcast_uid = str(row.get("podcast_uid") or "").strip()
        site_slug = str(row.get("site_slug") or "").strip()
        if not podcast_uid or not site_slug:
            continue
        if not select_all and podcast_uid not in requested:
            continue
        rows.append(row)

    for row in rows:
        podcast_uid = str(row.get("podcast_uid") or "").strip()
        site_slug = str(row.get("site_slug") or "").strip()
        latest = read_json(
            global_episodes_dir(podcast_uid, root=root_path) / "latest.json", default={}
        )
        if not isinstance(latest, dict):
            latest = {}
        if not latest.get("episodes") and row.get("apple_collection_id"):
            apple_id = str(row.get("apple_collection_id"))
            legacy_dir = root_path / "data" / "archive" / "canonical" / key / "podcasts"
            candidates = [legacy_dir / f"{apple_id}.json"]
            candidates.extend(sorted(legacy_dir.glob(f"*{apple_id}.json")))
            for candidate in candidates:
                legacy = read_json(candidate, default=None)
                if not isinstance(legacy, dict):
                    continue
                feed = str(legacy.get("feed") or "").strip()
                if not feed:
                    continue
                record_feed_payload(
                    key, legacy.get("podcast", {}) or {}, feed, legacy, root=root_path
                )
                latest = read_json(
                    global_episodes_dir(podcast_uid, root=root_path) / "latest.json", default={}
                )
                if isinstance(latest, dict) and latest.get("episodes"):
                    break
        episodes = [
            _normalize_episode(ep, row=row, latest=latest, site_key=key, root=root_path)
            for ep in (latest.get("episodes", []) or [])
            if isinstance(ep, dict)
        ]
        if seed and not episodes:
            continue
        payload = {
            "version": 1,
            "site_key": key,
            "site_slug": site_slug,
            "podcast_uid": podcast_uid,
            "updated_at": latest.get("updated_at") or _now(),
            "episodes": episodes,
        }
        path = out_root / site_slug / "episodes.json"
        atomic_write_json(path, payload)
        if dirty_since_last_success:
            manifest_files.append(
                _manifest_file(root=root_path, site_key=key, site_slug=site_slug, path=path)
            )
        result.paths.append(path)
        result.podcasts += 1
        result.exported_podcast_uids.append(podcast_uid)
        index_rows.append(
            {
                "site_slug": site_slug,
                "podcast_uid": podcast_uid,
                "json": f"podcasts/{site_slug}/episodes.json",
                "count": len(payload["episodes"]),
            }
        )

    if select_all:
        atomic_write_json(
            root_path / "site" / "static" / "api" / key / "index.json",
            {"version": 1, "site_key": key, "podcasts": index_rows},
        )
    if dirty_since_last_success:
        _write_dirty_manifest(
            site_key=key,
            root=root_path,
            change_runs=change_runs,
            result=result,
            files=manifest_files,
        )
    if seed:
        source_runs = _all_global_changes(root=root_path) if seed else change_runs
        run_ids = sorted({str(run.get("run_id") or "") for run in source_runs if run.get("run_id")})
        previous = export_state or read_api_export_state(key, root=root_path)
        exported_run_ids = sorted(
            {str(run_id) for run_id in (previous.get("exported_run_ids", []) or [])} | set(run_ids)
        )[-200:]
        state_path = write_api_export_state(
            key,
            {
                **previous,
                "last_successful_export_at": _now(),
                "last_exported_global_run_id": (
                    run_ids[-1] if run_ids else previous.get("last_exported_global_run_id")
                ),
                "exported_run_ids": exported_run_ids,
                "last_exported_podcast_uids": sorted(set(result.exported_podcast_uids)),
            },
            root=root_path,
        )
        result.exported_run_ids = run_ids
        result.state_path = state_path
    return result
