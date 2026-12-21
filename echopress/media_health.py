from __future__ import annotations

import hashlib
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .changes import make_run_id
from .file_state import atomic_write_json, parse_datetime, read_json
from .identity import shard_for_id
from .site_archive import global_episodes_dir, global_podcast_path, site_membership
from .sites import site_key_from_args

DEFAULT_USER_AGENT = "PodrinBot/1.0"
TRANSIENT_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}
FALLBACK_HTTP_STATUSES = {403, 405, 501}
FAILED_HTTP_STATUSES = {404, 410}
OK_HTTP_STATUSES = {200, 206}


@dataclass(frozen=True)
class UrlCheckResult:
    url: str
    status: str
    http_status: int | None = None
    method: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class MediaHealthPolicy:
    max_episodes: int = 20
    stale_after_days: int = 90
    recent_episode_days: int = 30
    episode_gone_after: int = 3
    podcast_retired_after: int = 3
    retired_failed_ratio: float = 0.8
    timeout: float = 8.0
    user_agent: str = DEFAULT_USER_AGENT


@dataclass
class MediaHealthResult:
    run_id: str
    site_key: str
    dry_run: bool
    apply: bool
    summary: dict[str, int]
    selected_podcast_uids: list[str] = field(default_factory=list)
    checked_podcast_uids: list[str] = field(default_factory=list)
    dirty_podcast_uids: list[str] = field(default_factory=list)
    changes_path: Path | None = None


def _root(root: Path | None = None) -> Path:
    return (root or Path.cwd()).resolve()


def _now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def media_health_state_path(podcast_uid: str, *, root: Path | None = None) -> Path:
    uid = str(podcast_uid or "").strip()
    return (
        _root(root)
        / "data"
        / "state"
        / "media_health"
        / "global"
        / shard_for_id(uid)
        / f"{uid}.json"
    )


def read_media_health_state(podcast_uid: str, *, root: Path | None = None) -> dict[str, Any]:
    data = read_json(media_health_state_path(podcast_uid, root=root), default={})
    return data if isinstance(data, dict) else {}


def write_media_health_state(
    podcast_uid: str, state: dict[str, Any], *, root: Path | None = None
) -> Path:
    path = media_health_state_path(podcast_uid, root=root)
    payload = dict(state)
    payload["version"] = 1
    payload["podcast_uid"] = str(podcast_uid)
    atomic_write_json(path, payload)
    return path


def _request_status(
    url: str,
    *,
    method: str,
    timeout: float,
    user_agent: str,
    headers: dict[str, str] | None = None,
) -> tuple[int | None, str | None]:
    request_headers = {"User-Agent": user_agent}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.getcode() or 0), None
    except urllib.error.HTTPError as exc:
        return int(exc.code), None
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
        return None, str(exc)


def _classify_http_status(status: int | None, *, error: str | None = None) -> str:
    if status in OK_HTTP_STATUSES:
        return "ok"
    if status in FAILED_HTTP_STATUSES:
        return "failed"
    if status in TRANSIENT_HTTP_STATUSES or error:
        return "transient_failure"
    if status is None:
        return "unknown"
    if 400 <= status < 500:
        return "failed"
    if 300 <= status < 400:
        return "transient_failure"
    return "unknown"


def check_url_head_then_range_get(
    url: str,
    *,
    timeout: float = 8.0,
    user_agent: str = DEFAULT_USER_AGENT,
) -> UrlCheckResult:
    target = str(url or "").strip()
    if not target:
        return UrlCheckResult(url=target, status="unknown", error="missing_url")

    head_status, head_error = _request_status(
        target, method="HEAD", timeout=timeout, user_agent=user_agent
    )
    if head_status in OK_HTTP_STATUSES:
        return UrlCheckResult(url=target, status="ok", http_status=head_status, method="HEAD")
    if head_status in FAILED_HTTP_STATUSES:
        return UrlCheckResult(
            url=target,
            status="failed",
            http_status=head_status,
            method="HEAD",
        )

    should_try_range = bool(
        head_error
        or head_status is None
        or head_status in FALLBACK_HTTP_STATUSES
        or head_status in TRANSIENT_HTTP_STATUSES
    )
    if should_try_range:
        range_status, range_error = _request_status(
            target,
            method="GET",
            timeout=timeout,
            user_agent=user_agent,
            headers={"Range": "bytes=0-0"},
        )
        return UrlCheckResult(
            url=target,
            status=_classify_http_status(range_status, error=range_error),
            http_status=range_status,
            method="RANGE_GET",
            error=range_error,
        )

    return UrlCheckResult(
        url=target,
        status=_classify_http_status(head_status, error=head_error),
        http_status=head_status,
        method="HEAD",
        error=head_error,
    )


def check_episode_audio(
    episode: dict[str, Any],
    *,
    timeout: float = 8.0,
    user_agent: str = DEFAULT_USER_AGENT,
) -> UrlCheckResult:
    return check_url_head_then_range_get(
        str(episode.get("audio_url") or episode.get("enclosure_url") or "").strip(),
        timeout=timeout,
        user_agent=user_agent,
    )


def check_feed_url(
    feed_url: str,
    *,
    timeout: float = 8.0,
    user_agent: str = DEFAULT_USER_AGENT,
) -> UrlCheckResult:
    return check_url_head_then_range_get(feed_url, timeout=timeout, user_agent=user_agent)


def _episode_identity(episode: dict[str, Any]) -> tuple[str, str]:
    raw = (
        str(episode.get("id") or episode.get("slug") or "").strip()
        or str(episode.get("guid") or "").strip()
        or str(episode.get("audio_url") or "").strip()
        or f"{episode.get('title') or ''}|{episode.get('pub_date') or episode.get('published_at') or ''}"
    )
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()
    return digest, raw


def _episode_time(episode: dict[str, Any]) -> datetime | None:
    return parse_datetime(
        str(episode.get("published_at") or episode.get("pub_date") or episode.get("date") or "")
    )


def _latest_for_podcast(podcast_uid: str, *, root: Path) -> dict[str, Any]:
    data = read_json(global_episodes_dir(podcast_uid, root=root) / "latest.json", default={})
    return data if isinstance(data, dict) else {}


def _canonical_for_podcast(podcast_uid: str, *, root: Path) -> dict[str, Any]:
    data = read_json(global_podcast_path(podcast_uid, root=root), default={})
    return data if isinstance(data, dict) else {}


def _sorted_recent_episodes(latest: dict[str, Any], *, limit: int) -> list[dict[str, Any]]:
    episodes = [ep for ep in (latest.get("episodes", []) or []) if isinstance(ep, dict)]
    episodes.sort(
        key=lambda ep: _episode_time(ep) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return episodes[:limit]


def _should_select(
    state: dict[str, Any],
    latest: dict[str, Any],
    *,
    now: datetime,
    policy: MediaHealthPolicy,
) -> bool:
    checked_at = parse_datetime(str(state.get("checked_at") or ""))
    if checked_at is None:
        return True
    if now - checked_at >= timedelta(days=policy.stale_after_days):
        return True
    if str(state.get("podcast_status") or "unknown") != "ok":
        return True
    newest = None
    for episode in latest.get("episodes", []) or []:
        if isinstance(episode, dict):
            episode_dt = _episode_time(episode)
            if episode_dt and (newest is None or episode_dt > newest):
                newest = episode_dt
    return bool(newest and now - newest <= timedelta(days=policy.recent_episode_days))


def select_media_health_podcasts(
    *,
    site_key: str = "se",
    podcast_uid: str | None = None,
    limit: int = 500,
    now: datetime | None = None,
    root: Path | None = None,
    policy: MediaHealthPolicy | None = None,
) -> list[dict[str, Any]]:
    root_path = _root(root)
    current = _now(now)
    active_policy = policy or MediaHealthPolicy()
    if podcast_uid:
        uid = str(podcast_uid).strip()
        latest = _latest_for_podcast(uid, root=root_path)
        canonical = _canonical_for_podcast(uid, root=root_path)
        return [
            {
                "podcast_uid": uid,
                "feed_url": latest.get("feed_url") or canonical.get("feed_url"),
                "site_key": site_key_from_args(site_key),
            }
        ]

    selected: list[dict[str, Any]] = []
    for row in site_membership(site_key, root=root_path):
        uid = str(row.get("podcast_uid") or "").strip()
        if not uid:
            continue
        latest = _latest_for_podcast(uid, root=root_path)
        state = read_media_health_state(uid, root=root_path)
        if not _should_select(state, latest, now=current, policy=active_policy):
            continue
        selected.append(row)
        if limit and len(selected) >= limit:
            break
    return selected


def _update_episode_record(
    *,
    previous: dict[str, Any],
    episode: dict[str, Any],
    result: UrlCheckResult,
    now: datetime,
    policy: MediaHealthPolicy,
) -> dict[str, Any]:
    old_failures = int(previous.get("consecutive_failures") or 0)
    if result.status == "ok":
        failures = 0
        first_failure_at = None
        last_success_at = _iso(now)
        status = "ok"
    else:
        failures = old_failures + 1
        first_failure_at = previous.get("first_failure_at") or _iso(now)
        last_success_at = previous.get("last_success_at")
        status = result.status
        if result.status == "failed" and failures >= policy.episode_gone_after:
            status = "gone_candidate"
    episode_key, episode_id = _episode_identity(episode)
    return {
        "episode_id": episode_id,
        "guid": str(episode.get("guid") or "").strip() or None,
        "audio_url": str(episode.get("audio_url") or "").strip() or None,
        "status": status,
        "http_status": result.http_status,
        "method": result.method,
        "checked_at": _iso(now),
        "consecutive_failures": failures,
        "first_failure_at": first_failure_at,
        "last_success_at": last_success_at,
        "key": episode_key,
    }


def _podcast_status(
    *,
    previous: dict[str, Any],
    feed_result: UrlCheckResult,
    episode_summary: dict[str, int],
    now: datetime,
    policy: MediaHealthPolicy,
) -> tuple[str, int, str | None, str | None]:
    old_failures = int(previous.get("consecutive_podcast_failures") or 0)
    if feed_result.status == "ok":
        feed_failures = 0
        first_failure_at = None
        last_success_at = _iso(now)
    else:
        feed_failures = old_failures + 1
        first_failure_at = previous.get("first_podcast_failure_at") or _iso(now)
        last_success_at = previous.get("last_podcast_success_at")

    checked = max(1, int(episode_summary.get("checked") or 0))
    failed_count = int(episode_summary.get("failed") or 0) + int(
        episode_summary.get("gone_candidate") or 0
    )
    failed_ratio = failed_count / checked

    if (
        feed_failures >= policy.podcast_retired_after
        and failed_ratio >= policy.retired_failed_ratio
    ):
        status = "retired_candidate"
    elif feed_failures >= policy.podcast_retired_after:
        status = "feed_failed"
    elif feed_result.status != "ok":
        status = "degraded"
    elif failed_ratio >= policy.retired_failed_ratio and episode_summary.get("checked"):
        status = "media_failed"
    else:
        status = "ok"
    return status, feed_failures, first_failure_at, last_success_at


def _empty_summary() -> dict[str, int]:
    return {
        "podcasts_selected": 0,
        "podcasts_checked": 0,
        "episodes_checked": 0,
        "audio_ok": 0,
        "audio_failed": 0,
        "audio_transient": 0,
        "feed_ok": 0,
        "feed_failed": 0,
        "marked_degraded": 0,
        "marked_retired_candidate": 0,
    }


def _media_health_change_path(run_id: str, *, root: Path) -> Path:
    return root / "data" / "archive" / "changes" / "media_health" / f"{run_id}.json"


def _write_media_health_changes(
    *,
    run_id: str,
    site_key: str,
    summary: dict[str, int],
    dirty_podcast_uids: list[str],
    checked: list[dict[str, Any]],
    root: Path,
) -> Path:
    path = _media_health_change_path(run_id, root=root)
    atomic_write_json(
        path,
        {
            "run_id": run_id,
            "scope": "media_health",
            "site_key": site_key,
            "created_at": _iso(_now()),
            "summary": summary,
            "dirty": {
                "podcasts": sorted(set(dirty_podcast_uids)),
                "episode_json": [],
                "hugo_pages": [],
                "charts": [],
            },
            "checked": checked,
        },
    )
    return path


def run_media_health(
    *,
    site_key: str = "se",
    podcast_uid: str | None = None,
    limit: int = 500,
    quarterly: bool = False,
    dry_run: bool = True,
    apply: bool = False,
    root: Path | None = None,
    now: datetime | None = None,
    policy: MediaHealthPolicy | None = None,
    checker: Callable[..., UrlCheckResult] = check_url_head_then_range_get,
) -> MediaHealthResult:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    current = _now(now)
    active_policy = policy or MediaHealthPolicy()
    effective_limit = int(limit or 0)
    run_id = make_run_id(current)
    selected = select_media_health_podcasts(
        site_key=key,
        podcast_uid=podcast_uid,
        limit=effective_limit,
        now=current,
        root=root_path,
        policy=active_policy,
    )
    if effective_limit:
        selected = selected[:effective_limit]
    summary = _empty_summary()
    summary["podcasts_selected"] = len(selected)
    result = MediaHealthResult(
        run_id=run_id,
        site_key=key,
        dry_run=bool(dry_run),
        apply=bool(apply),
        summary=summary,
        selected_podcast_uids=[
            str(row.get("podcast_uid") or "").strip()
            for row in selected
            if str(row.get("podcast_uid") or "").strip()
        ],
    )
    if dry_run and not apply:
        return result

    dirty: list[str] = []
    checked_rows: list[dict[str, Any]] = []
    for row in selected:
        uid = str(row.get("podcast_uid") or "").strip()
        if not uid:
            continue
        latest = _latest_for_podcast(uid, root=root_path)
        canonical = _canonical_for_podcast(uid, root=root_path)
        feed_url = str(
            row.get("feed_url") or latest.get("feed_url") or canonical.get("feed_url") or ""
        )
        previous_state = read_media_health_state(uid, root=root_path)
        previous_status = str(previous_state.get("podcast_status") or "unknown")
        old_episode_records = previous_state.get("episodes", {})
        if not isinstance(old_episode_records, dict):
            old_episode_records = {}

        episode_records: dict[str, Any] = {}
        episode_summary = {"checked": 0, "ok": 0, "failed": 0, "unknown": 0, "gone_candidate": 0}
        for episode in _sorted_recent_episodes(latest, limit=active_policy.max_episodes):
            audio_url = str(episode.get("audio_url") or "").strip()
            if not audio_url:
                episode_summary["unknown"] += 1
                continue
            episode_key, _ = _episode_identity(episode)
            check = checker(
                audio_url,
                timeout=active_policy.timeout,
                user_agent=active_policy.user_agent,
            )
            record = _update_episode_record(
                previous=old_episode_records.get(episode_key, {}),
                episode=episode,
                result=check,
                now=current,
                policy=active_policy,
            )
            episode_records[episode_key] = {k: v for k, v in record.items() if k != "key"}
            episode_summary["checked"] += 1
            summary["episodes_checked"] += 1
            if record["status"] == "ok":
                episode_summary["ok"] += 1
                summary["audio_ok"] += 1
            elif record["status"] == "transient_failure":
                episode_summary["failed"] += 1
                summary["audio_transient"] += 1
            else:
                episode_summary["failed"] += 1
                if record["status"] == "gone_candidate":
                    episode_summary["gone_candidate"] += 1
                summary["audio_failed"] += 1

        feed_check = (
            checker(feed_url, timeout=active_policy.timeout, user_agent=active_policy.user_agent)
            if feed_url
            else UrlCheckResult(url="", status="unknown", error="missing_feed_url")
        )
        if feed_check.status == "ok":
            summary["feed_ok"] += 1
        else:
            summary["feed_failed"] += 1

        podcast_status, feed_failures, first_failure_at, last_success_at = _podcast_status(
            previous=previous_state,
            feed_result=feed_check,
            episode_summary=episode_summary,
            now=current,
            policy=active_policy,
        )
        summary["podcasts_checked"] += 1
        if podcast_status == "degraded":
            summary["marked_degraded"] += 1
        if podcast_status == "retired_candidate":
            summary["marked_retired_candidate"] += 1
        if podcast_status != previous_status:
            dirty.append(uid)

        state = {
            "version": 1,
            "podcast_uid": uid,
            "feed_url": feed_url or None,
            "checked_at": _iso(current),
            "podcast_status": podcast_status,
            "consecutive_podcast_failures": feed_failures,
            "first_podcast_failure_at": first_failure_at,
            "last_podcast_success_at": last_success_at,
            "episode_summary": episode_summary,
            "episodes": episode_records,
        }
        if apply:
            write_media_health_state(uid, state, root=root_path)
        checked_rows.append(
            {
                "podcast_uid": uid,
                "podcast_status": podcast_status,
                "episodes_checked": episode_summary["checked"],
                "feed_status": feed_check.status,
            }
        )
        result.checked_podcast_uids.append(uid)

    result.dirty_podcast_uids = sorted(set(dirty))
    if apply:
        result.changes_path = _write_media_health_changes(
            run_id=run_id,
            site_key=key,
            summary=summary,
            dirty_podcast_uids=result.dirty_podcast_uids,
            checked=checked_rows,
            root=root_path,
        )
    return result
