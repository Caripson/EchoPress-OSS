from __future__ import annotations

import concurrent.futures
import email.utils
import hashlib
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.client import IncompleteRead
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from .changes import empty_dirty, empty_feed_summary, make_run_id, write_global_change_log
from .config import load_settings
from .file_state import (
    append_due,
    due_queue_latest_by_uid,
    feed_cache_path,
    iter_due,
    parse_datetime,
    read_feed_state,
)
from .identity import podcast_uid_for_feed_url
from .scheduler import schedule_next_check
from .site_archive import record_feed_payload, write_global_feed_state
from .site_archive import global_episodes_dir, podcast_sites, site_membership
from .site_archive import sync_current_site_to_new_archive, sync_legacy_canonical_to_new_archive
from .utils import ascii_slug, dump_json, episode_data_path, sanitize_html, slugify

ITUNES_NS = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
_FREQ_THRESHOLD_HOURS = float(os.environ.get("ECHOPRESS_FREQ_THRESHOLD_H", "48"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: str | None) -> datetime | None:
    return parse_datetime(value)


def _file_mtime(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except OSError:
        return None


def _http_get(url: str, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "EchoPress/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except (TimeoutError, URLError, IncompleteRead):
        return b""


def _http_get_conditional(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout: float = 60.0,
) -> tuple[int, bytes | None, dict[str, str]]:
    headers = {"User-Agent": "EchoPress/1.0"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", resp.getcode())
            response_headers = {k: v for k, v in resp.getheaders()}
            try:
                body = resp.read()
            except IncompleteRead:
                return 599, None, response_headers
            return code, body, response_headers
    except HTTPError as exc:
        headers_out = {k: v for k, v in (exc.headers.items() if exc.headers else [])}
        if exc.code == 304:
            return 304, None, headers_out
        return exc.code, None, headers_out
    except (TimeoutError, URLError):
        return 599, None, {}


def _lookup_feed_url(podcast_id: str, timeout: float = 20.0) -> str | None:
    try:
        params = urllib.parse.urlencode({"id": str(podcast_id), "entity": "podcast"})
        raw = _http_get(f"{ITUNES_LOOKUP_URL}?{params}", timeout=timeout)
        data = json.loads(raw.decode("utf-8"))
        for it in data.get("results", []) or []:
            if str(it.get("collectionId")) == str(podcast_id) and it.get("feedUrl"):
                return str(it.get("feedUrl"))
    except Exception:
        return None
    return None


def _parse_rfc2822(value: str, *, fallback: str | None = None) -> str:
    try:
        dt = email.utils.parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return _now() if fallback is None else fallback


def _norm_duration(value: str | None) -> str | None:
    if not value:
        return None
    import re

    text = re.sub(r"[^0-9]", ":", str(value))
    text = re.sub(r":+", ":", text).strip(":")
    if not text:
        return None
    parts = [p for p in text.split(":") if p][-3:]
    try:
        nums = [int(p) for p in parts]
    except Exception:
        return None
    while len(nums) < 3:
        nums.insert(0, 0)
    h, m, s = nums[-3], nums[-2], nums[-1]
    if s >= 60:
        m += s // 60
        s = s % 60
    if m >= 60:
        h += m // 60
        m = m % 60
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


@dataclass
class Episode:
    guid: str
    title: str
    pub_date: str
    audio_url: str | None
    duration: str | None
    link: str | None
    description: str
    slug: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "guid": self.guid,
            "title": self.title,
            "pub_date": self.pub_date,
            "audio_url": self.audio_url,
            "duration": self.duration,
            "link": self.link,
            "description": self.description,
            "slug": self.slug,
        }


def parse_feed(feed_url: str, limit: int | None = None) -> dict[str, Any]:
    return _parse_feed_xml(_http_get(feed_url), limit=limit)


def _parse_feed_xml(
    xml_bytes: bytes, *, limit: int | None = None, fallback_date: str | None = None
) -> dict[str, Any]:
    if not xml_bytes:
        return {"title": "", "image": None, "description": "", "episodes": []}
    root = ET.fromstring(xml_bytes)
    channel = root.find("channel")
    title = (channel.findtext("title") if channel is not None else None) or ""
    description = ""
    image_url = None
    if channel is not None:
        it_summary = channel.find(f"{ITUNES_NS}summary")
        description = (
            (it_summary.text if it_summary is not None and it_summary.text else None)
            or channel.findtext("description")
            or ""
        )
        image_el = channel.find("image/url")
        if image_el is not None and image_el.text:
            image_url = image_el.text
        else:
            it_image = channel.find(f"{ITUNES_NS}image")
            if it_image is not None:
                image_url = it_image.attrib.get("href")

    items = channel.findall("item") if channel is not None else []
    if limit and limit > 0:
        items = items[:limit]
    episodes: list[dict[str, Any]] = []
    for item in items:
        guid = item.findtext("guid") or item.findtext("link") or ""
        ep_title = item.findtext("title") or "Untitled"
        pub_raw = item.findtext("pubDate") or ""
        enclosure = item.find("enclosure")
        duration_el = item.find(f"{ITUNES_NS}duration")
        encoded = item.find(f"{CONTENT_NS}encoded")
        desc_raw = (
            encoded.text if encoded is not None and encoded.text else item.findtext("description")
        )
        episodes.append(
            Episode(
                guid=guid,
                title=ep_title,
                pub_date=_parse_rfc2822(pub_raw, fallback=fallback_date),
                audio_url=enclosure.attrib.get("url") if enclosure is not None else None,
                duration=_norm_duration(duration_el.text if duration_el is not None else None),
                link=item.findtext("link"),
                description=sanitize_html(desc_raw or ""),
                slug=ascii_slug(ep_title) or ascii_slug(guid),
            ).to_dict()
        )
    return {
        "title": title,
        "image": image_url,
        "description": sanitize_html(description),
        "episodes": episodes,
    }


def _compute_cadence(episodes: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    from statistics import median

    times: list[datetime] = []
    for ep in sorted(episodes, key=lambda x: x.get("pub_date", ""), reverse=True)[:10]:
        try:
            times.append(datetime.fromisoformat(str(ep.get("pub_date")).replace("Z", "+00:00")))
        except Exception:
            continue
    if not times:
        return None, None
    intervals = [(times[i] - times[i + 1]).total_seconds() / 3600.0 for i in range(len(times) - 1)]
    intervals = [x for x in intervals if x > 0]
    last_h = (datetime.now(timezone.utc) - times[0].astimezone(timezone.utc)).total_seconds() / 3600
    return (median(intervals) if intervals else None, last_h)


def _load_feed_overrides(site_dir: Path) -> list[dict[str, Any]]:
    path = site_dir / "data" / "feed_overrides.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return list(data.get("podcasts", []) or [])


def _load_yaml_feed_overrides(site_dir: Path, country: str) -> dict[str, dict[str, Any]]:
    try:
        import yaml  # type: ignore
    except Exception:
        return {}
    path = site_dir / "config" / f"feed_overrides.{country}.yml"
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for it in data.get("podcasts", []) or []:
        pid = str(it.get("id", ""))
        feed = it.get("feedUrl")
        if pid and feed:
            out[pid] = {"id": pid, "feedUrl": feed, "note": it.get("note")}
    return out


def _load_yaml_exclusions(site_dir: Path, country: str) -> tuple[set[str], set[str]]:
    try:
        import yaml  # type: ignore
    except Exception:
        return set(), set()
    path = site_dir / "config" / f"exclusions.{country}.yml"
    if not path.exists():
        return set(), set()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return set(), set()
    pids = {str(it.get("id", "")) for it in data.get("podcasts", []) or [] if it.get("id")}
    guids = {str(it.get("guid", "")) for it in data.get("episodes", []) or [] if it.get("guid")}
    return pids, guids


def _load_yaml_frequent(site_dir: Path, country: str) -> set[str]:
    try:
        import yaml  # type: ignore
    except Exception:
        return set()
    path = site_dir / "config" / f"frequent.{country}.yml"
    if not path.exists():
        return set()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return set()
    out: set[str] = set()
    for it in data.get("podcasts", []) or []:
        pid = str(it.get("id", "")) if isinstance(it, dict) else str(it)
        if pid:
            out.add(pid)
    return out


def _valid_feed_url(feed: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(feed)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _next_check_at(
    episodes: list[dict[str, Any]], *, frequent: bool, failed: bool, fail_count: int
) -> str:
    if failed:
        hours = min(24 * 7, max(1, 2 ** min(fail_count, 6)))
    else:
        med_h, last_h = _compute_cadence(episodes)
        high_cadence = (
            frequent
            or (last_h is not None and last_h <= _FREQ_THRESHOLD_HOURS)
            or (med_h is not None and med_h <= _FREQ_THRESHOLD_HOURS)
        )
        hours = 1 if high_cadence else 24 * 7
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _latest_episode_pub_date(episodes: list[dict[str, Any]]) -> str | None:
    newest: datetime | None = None
    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        pub = parse_datetime(str(ep.get("pub_date") or ""))
        if pub and (newest is None or pub > newest):
            newest = pub
    return _iso(newest) if newest else None


def _episode_hash(ep: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(ep, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _episode_change_counts(
    podcast_uid: str, episodes: list[dict[str, Any]], *, root: Path | None = None
) -> tuple[int, int]:
    index_path = global_episodes_dir(podcast_uid, root=root) / "episode_index.json"
    old_index = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    created = 0
    updated = 0
    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        guid = str(ep.get("guid") or ep.get("link") or "").strip()
        if not guid:
            continue
        digest = _episode_hash(ep)
        old = old_index.get(guid) if isinstance(old_index, dict) else None
        if not old:
            created += 1
        elif isinstance(old, dict) and old.get("hash") != digest:
            updated += 1
    return created, updated


def _pod_for_uid(
    podcast_uid: str, state: dict[str, Any], *, preferred_site: str = "se", root: Path | None = None
) -> tuple[str, dict[str, Any]]:
    sites = (
        list(state.get("sites", []) or [])
        or podcast_sites(podcast_uid, root=root)
        or [preferred_site]
    )
    ordered = [preferred_site] + [site for site in sites if site != preferred_site]
    for site in ordered:
        for row in site_membership(site, root=root):
            if str(row.get("podcast_uid") or "") == podcast_uid:
                return site, {
                    "id": row.get("apple_collection_id") or podcast_uid,
                    "name": row.get("title") or state.get("title") or podcast_uid,
                    "feedUrl": row.get("feed_url") or state.get("feed_url"),
                    "slug": row.get("site_slug"),
                }
    return preferred_site, {
        "id": podcast_uid,
        "name": state.get("title") or podcast_uid,
        "feedUrl": state.get("feed_url"),
    }


@dataclass
class BootstrapDueResult:
    site_key: str
    considered: int = 0
    scheduled: int = 0
    skipped: int = 0
    scanned_memberships: int = 0
    feed_states_created: int = 0
    due_entries_added: int = 0
    skipped_existing_state: int = 0
    skipped_unresolved: int = 0
    transitional_fallback: bool = False


def bootstrap_due_queue(
    site_key: str = "se",
    *,
    limit: int = 10000,
    now: datetime | None = None,
    root: Path | None = None,
    if_needed: bool = False,
) -> BootstrapDueResult:
    root_path = (root or Path.cwd()).resolve()
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rows = site_membership(site_key, root=root_path)
    fallback_used = False
    if not rows:
        # Transitional fallback while old canonical/current data still seeds site refs.
        sync_current_site_to_new_archive(site_key, root=root_path)
        sync_legacy_canonical_to_new_archive(site_key, root=root_path)
        rows = site_membership(site_key, root=root_path)
        fallback_used = True
    result = BootstrapDueResult(site_key=site_key, transitional_fallback=fallback_used)
    latest_due_by_uid = due_queue_latest_by_uid(root=root_path) if if_needed else {}
    for row in rows[:limit]:
        result.considered += 1
        result.scanned_memberships += 1
        podcast_uid = str(row.get("podcast_uid") or "").strip()
        feed_url = str(row.get("feed_url") or "").strip()
        if not podcast_uid or not feed_url:
            result.skipped += 1
            result.skipped_unresolved += 1
            continue
        state = read_feed_state(podcast_uid, root=root_path)
        if not state:
            write_global_feed_state(
                podcast_uid,
                feed_url=feed_url,
                site_key=site_key,
                state={
                    "status": "pending",
                    "site_slug": row.get("site_slug"),
                    "title": row.get("title"),
                    "next_check_at": _iso(current),
                    "fail_count": 0,
                },
                root=root_path,
            )
            result.feed_states_created += 1
            state = read_feed_state(podcast_uid, root=root_path)
        next_check = parse_datetime(str(state.get("next_check_at") or ""))
        schedule_at = next_check or current
        if if_needed:
            existing_due = latest_due_by_uid.get(podcast_uid)
            if existing_due is not None and existing_due >= schedule_at:
                result.skipped += 1
                result.skipped_existing_state += 1
                continue
            if next_check is not None and next_check > current:
                result.skipped += 1
                result.skipped_existing_state += 1
                continue
        if next_check is None or next_check <= current:
            append_due(podcast_uid, schedule_at, priority=80, root=root_path)
            result.scheduled += 1
            result.due_entries_added += 1
        else:
            result.skipped += 1
            result.skipped_existing_state += 1
    return result


def ingest_due_feeds(
    *,
    batch_limit: int = 500,
    per_podcast: int | None = None,
    now: datetime | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    root_path = (root or Path.cwd()).resolve()
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    due_rows = iter_due(now=current, limit=batch_limit, root=root_path)
    run_id = make_run_id(current)
    summary = empty_feed_summary()
    dirty = empty_dirty()
    checked: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    summary["feeds_due"] = len(due_rows)
    if not due_rows:
        print("no due feeds; run feeds-bootstrap-due or wait for scheduled due entries")
        log_path = write_global_change_log(
            run_id=run_id,
            summary=summary,
            dirty=dirty,
            checked=checked,
            errors=errors,
            root=root_path,
        )
        return {"run_id": run_id, "change_log": log_path, "summary": summary, "dirty": dirty}

    for row in due_rows:
        podcast_uid = str(row.get("podcast_uid") or "")
        state = read_feed_state(podcast_uid, root=root_path)
        feed_url = str(state.get("feed_url") or "").strip()
        if not feed_url:
            checked.append({"podcast_uid": podcast_uid, "status": "unresolved"})
            continue
        summary["feeds_checked"] += 1
        site_key, pod = _pod_for_uid(podcast_uid, state, root=root_path)
        xml_path = feed_cache_path(podcast_uid, root=root_path)
        started = time.time()
        code, body, headers = _http_get_conditional(
            feed_url,
            etag=state.get("etag"),
            last_modified=state.get("last_modified"),
        )
        duration_ms = int((time.time() - started) * 1000)
        etag = headers.get("ETag") or headers.get("Etag") or state.get("etag")
        last_modified = (
            headers.get("Last-Modified")
            or headers.get("Last-modified")
            or state.get("last_modified")
        )
        try:
            if code == 304:
                next_check = schedule_next_check(state, {"status": "304"}, current)
                write_global_feed_state(
                    podcast_uid,
                    feed_url=feed_url,
                    site_key=site_key,
                    state={
                        **state,
                        "etag": etag,
                        "last_modified": last_modified,
                        "last_checked_at": _iso(current),
                        "next_check_at": _iso(next_check),
                        "http_status": code,
                        "status": "unchanged",
                        "duration_ms": duration_ms,
                    },
                    root=root_path,
                )
                append_due(
                    podcast_uid, next_check, priority=int(row.get("priority") or 80), root=root_path
                )
                summary["feeds_unchanged"] += 1
                checked.append(
                    {"podcast_uid": podcast_uid, "status": "unchanged", "http_status": code}
                )
                continue

            if code == 200 and body is not None:
                xml_path.parent.mkdir(parents=True, exist_ok=True)
                xml_path.write_bytes(body)
                data = _parse_feed_xml(
                    body, limit=(None if per_podcast in (None, 0) else per_podcast)
                )
                episodes = data.get("episodes", []) or []
                created, updated = _episode_change_counts(podcast_uid, episodes, root=root_path)
                payload = {
                    "podcast": pod,
                    "feed": feed_url,
                    "country": site_key,
                    "title": data.get("title"),
                    "episodes": episodes,
                    "image": data.get("image"),
                    "description": data.get("description", ""),
                }
                if created or updated:
                    record_feed_payload(site_key, pod, feed_url, payload, root=root_path)
                    dirty["podcasts"].append(podcast_uid)
                    dirty["episode_json"].append(podcast_uid)
                    summary["feeds_updated"] += 1
                    summary["episodes_created"] += created
                    summary["episodes_updated"] += updated
                    status = "updated"
                else:
                    summary["feeds_unchanged"] += 1
                    status = "unchanged"
                latest_pub = _latest_episode_pub_date(episodes)
                next_check = schedule_next_check(
                    state,
                    {"status": status, "episodes": episodes, "latest_pub_date": latest_pub},
                    current,
                )
                write_global_feed_state(
                    podcast_uid,
                    feed_url=feed_url,
                    site_key=site_key,
                    state={
                        **state,
                        "etag": etag,
                        "last_modified": last_modified,
                        "last_checked_at": _iso(current),
                        "last_fetch_at": _iso(current),
                        "latest_episode_pub_date": latest_pub,
                        "next_check_at": _iso(next_check),
                        "http_status": code,
                        "status": "ok",
                        "fail_count": 0,
                        "raw_xml_path": str(xml_path),
                        "duration_ms": duration_ms,
                    },
                    root=root_path,
                )
                append_due(
                    podcast_uid, next_check, priority=int(row.get("priority") or 80), root=root_path
                )
                checked.append(
                    {
                        "podcast_uid": podcast_uid,
                        "status": status,
                        "http_status": code,
                        "episodes_created": created,
                        "episodes_updated": updated,
                    }
                )
                continue

            fail_count = int(state.get("fail_count") or 0) + 1
            next_check = schedule_next_check(
                state,
                {"status": "failed", "failed": True, "fail_count": fail_count},
                current,
            )
            write_global_feed_state(
                podcast_uid,
                feed_url=feed_url,
                site_key=site_key,
                state={
                    **state,
                    "etag": etag,
                    "last_modified": last_modified,
                    "last_checked_at": _iso(current),
                    "next_check_at": _iso(next_check),
                    "http_status": code,
                    "status": "degraded" if xml_path.exists() else "failed",
                    "fail_count": fail_count,
                    "duration_ms": duration_ms,
                },
                root=root_path,
            )
            append_due(
                podcast_uid, next_check, priority=int(row.get("priority") or 80), root=root_path
            )
            summary["feeds_failed"] += 1
            checked.append({"podcast_uid": podcast_uid, "status": "failed", "http_status": code})
            errors.append({"podcast_uid": podcast_uid, "status": code, "feed_url": feed_url})
        except Exception as exc:
            fail_count = int(state.get("fail_count") or 0) + 1
            next_check = schedule_next_check(
                state,
                {"status": "failed", "failed": True, "fail_count": fail_count},
                current,
            )
            write_global_feed_state(
                podcast_uid,
                feed_url=feed_url,
                site_key=site_key,
                state={
                    **state,
                    "last_checked_at": _iso(current),
                    "next_check_at": _iso(next_check),
                    "status": "degraded" if xml_path.exists() else "failed",
                    "fail_count": fail_count,
                },
                root=root_path,
            )
            append_due(
                podcast_uid, next_check, priority=int(row.get("priority") or 80), root=root_path
            )
            summary["feeds_failed"] += 1
            errors.append({"podcast_uid": podcast_uid, "error": str(exc), "feed_url": feed_url})
            checked.append({"podcast_uid": podcast_uid, "status": "failed"})

    log_path = write_global_change_log(
        run_id=run_id,
        summary=summary,
        dirty=dirty,
        checked=checked,
        errors=errors,
        root=root_path,
    )
    return {"run_id": run_id, "change_log": log_path, "summary": summary, "dirty": dirty}


def update_feeds_from_charts(
    country: str = "se",
    per_podcast: int | None = None,
    delay_sec: float = 0.2,
    max_workers: int | None = None,
    batch_limit: int | None = None,
    podcast_ids: list[str] | set[str] | None = None,
) -> list[Path]:
    settings = load_settings()
    allowed_ids: set[str] | None = None
    if podcast_ids is not None:
        allowed_ids = {str(pid).strip() for pid in podcast_ids if str(pid).strip()}
    charts_path = settings.site_dir / "data" / "charts" / f"{country}.json"
    if not charts_path.exists():
        raise SystemExit(
            "Charts data not found: "
            f"{charts_path}. Run `python -m echopress.cli charts --country {country}` first."
        )
    charts = json.loads(charts_path.read_text(encoding="utf-8"))

    genres_dir = settings.site_dir / "data" / "charts" / "genres" / country
    if genres_dir.exists():
        by_id = {str(p.get("id")): p for p in charts.get("podcasts", [])}
        added = 0
        for path in sorted(genres_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            for item in data.get("podcasts", []) or []:
                pid = str(item.get("id", ""))
                if pid and pid not in by_id:
                    by_id[pid] = item
                    charts.setdefault("podcasts", []).append(item)
                    added += 1
        if added:
            print(f"[feeds] Expanded podcast set with per-genre charts: +{added}")

    overrides = _load_feed_overrides(settings.site_dir)
    yaml_overrides = _load_yaml_feed_overrides(settings.site_dir, country)
    if yaml_overrides:
        overrides = list(yaml_overrides.values())
    if os.environ.get("ECHOPRESS_IGNORE_OVERRIDES", "0") not in ("1", "true", "True"):
        podcasts = list(charts.get("podcasts", []) or [])
        by_id = {str(p.get("id")): p for p in podcasts}
        for override in overrides:
            pid = str(override.get("id", ""))
            if not pid:
                continue
            if pid in by_id:
                by_id[pid].update({k: v for k, v in override.items() if v is not None})
            elif allowed_ids is None or pid in allowed_ids:
                podcasts.append(override)
        charts["podcasts"] = podcasts

    override_by_id = {str(override.get("id")): override for override in overrides}
    excluded_podcasts, excluded_guids = _load_yaml_exclusions(settings.site_dir, country)
    frequent_ids = _load_yaml_frequent(settings.site_dir, country)
    config_markers = [
        t
        for t in (
            _file_mtime(settings.site_dir / "config" / f"feed_overrides.{country}.yml"),
            _file_mtime(settings.site_dir / "config" / f"exclusions.{country}.yml"),
            _file_mtime(settings.site_dir / "config" / f"frequent.{country}.yml"),
        )
        if t is not None
    ]
    latest_config_change = max(config_markers) if config_markers else None

    out_dir = settings.site_dir / "data" / "episodes"
    out_dir.mkdir(parents=True, exist_ok=True)
    pods: list[dict[str, Any]] = []
    seen: set[str] = set()
    for pod in charts.get("podcasts", []) or []:
        pid = str(pod.get("id", ""))
        if allowed_ids is not None and pid not in allowed_ids:
            continue
        if pid and pid not in seen:
            seen.add(pid)
            pods.append(pod)
    if batch_limit and batch_limit > 0:
        pods = pods[:batch_limit]

    if max_workers is None:
        env_workers = os.getenv("ECHOPRESS_FEED_WORKERS", "").strip()
        try:
            max_workers = int(env_workers) if env_workers else (6 if len(pods) > 10 else 1)
        except ValueError:
            max_workers = 6 if len(pods) > 10 else 1
    max_workers = max(1, max_workers)
    written: list[Path] = []
    print("[feeds] Resolving feed URLs and parsing episodes...")
    print("[feeds] Global file state: on")
    print_lock = threading.Lock()

    def log(message: str) -> None:
        with print_lock:
            print(message)

    def process_pod(pod: dict[str, Any]) -> list[Path]:
        local_written: list[Path] = []
        pod_id = str(pod.get("id", "")).strip()
        if not pod_id:
            return local_written
        name = str(pod.get("name") or "")
        if pod_id in excluded_podcasts:
            log(f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) - excluded")
            return local_written

        feed = str(pod.get("feedUrl") or "").strip()
        source = "itunes"
        if not feed and override_by_id.get(pod_id, {}).get("feedUrl"):
            feed = str(override_by_id[pod_id].get("feedUrl"))
            source = "fallback"
        if not feed:
            lookup = _lookup_feed_url(pod_id)
            if lookup:
                feed = lookup
                source = "lookup"
        if feed and not _valid_feed_url(feed):
            log(f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) - invalid_feed_url: {feed}")
            return local_written

        data: dict[str, Any] = {"episodes": [], "image": None, "description": ""}
        made_request = False
        if feed:
            limit = None if per_podcast in (None, 0) else int(per_podcast)
            podcast_uid = podcast_uid_for_feed_url(feed)
            xml_path = feed_cache_path(podcast_uid)
            state = read_feed_state(podcast_uid)
            next_check = _parse_timestamp(state.get("next_check_at"))
            json_slug = slugify(f"{name}-{pod_id}")
            json_path = episode_data_path(out_dir, json_slug, country)
            can_skip = False
            if next_check and next_check > datetime.now(timezone.utc) and xml_path.exists():
                state_feed = str(state.get("feed_url") or "")
                feed_changed = bool(state_feed) and state_feed != feed
                last_fetch = _parse_timestamp(state.get("last_fetch_at"))
                config_stale = (
                    latest_config_change and last_fetch and latest_config_change > last_fetch
                )
                can_skip = not feed_changed and not config_stale
            if can_skip and json_path.exists():
                log(
                    f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) - skipped (next_check_at in future)"
                )
                return local_written
            if can_skip and xml_path.exists():
                try:
                    data = _parse_feed_xml(xml_path.read_bytes(), limit=limit)
                except Exception:
                    data = {"episodes": [], "image": None, "description": ""}
            else:
                started = time.time()
                code, body, headers = _http_get_conditional(
                    feed,
                    etag=state.get("etag"),
                    last_modified=state.get("last_modified"),
                )
                made_request = True
                duration_ms = int((time.time() - started) * 1000)
                etag = headers.get("ETag") or headers.get("Etag") or state.get("etag")
                last_modified = (
                    headers.get("Last-Modified")
                    or headers.get("Last-modified")
                    or state.get("last_modified")
                )
                failed = code not in (200, 304)
                fail_count = int(state.get("fail_count") or 0) + 1 if failed else 0
                if code == 200 and body is not None:
                    xml_path.parent.mkdir(parents=True, exist_ok=True)
                    xml_path.write_bytes(body)
                    data = _parse_feed_xml(body, limit=limit)
                    log(
                        f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) <- {source} feed: {feed} - status=200, bytes={len(body)}"
                    )
                elif code == 304 and xml_path.exists():
                    data = _parse_feed_xml(xml_path.read_bytes(), limit=limit)
                    log(
                        f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) <- {source} feed: {feed} - status=304"
                    )
                else:
                    if xml_path.exists():
                        try:
                            data = _parse_feed_xml(xml_path.read_bytes(), limit=limit)
                        except Exception:
                            data = {"episodes": [], "image": None, "description": ""}
                    log(
                        f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) <- {source} feed: {feed} - status={code}"
                    )
                next_check_text = _next_check_at(
                    data.get("episodes", []),
                    frequent=pod_id in frequent_ids,
                    failed=failed,
                    fail_count=fail_count,
                )
                write_global_feed_state(
                    podcast_uid,
                    feed_url=feed,
                    site_key=country,
                    state={
                        **state,
                        "apple_collection_ids": {
                            **(
                                state.get("apple_collection_ids", {})
                                if isinstance(state.get("apple_collection_ids"), dict)
                                else {}
                            ),
                            country: pod_id,
                        },
                        "duration_ms": duration_ms,
                        "etag": etag,
                        "fail_count": fail_count,
                        "http_status": code,
                        "last_fetch_at": _now(),
                        "last_modified": last_modified,
                        "next_check_at": next_check_text,
                        "raw_xml_path": str(xml_path),
                        "status": "ok" if not failed else "error",
                    },
                )
                next_due = parse_datetime(next_check_text)
                if next_due:
                    append_due(podcast_uid, next_due, priority=80)
        else:
            log(f"[feeds] #{pod.get('rank','?')} {name} ({pod_id}) - missing_feed_url")

        pod_name = pod.get("name") or data.get("title") or ""
        artwork = pod.get("artworkUrl") or pod.get("artworkUrl100") or data.get("image")
        slug = slugify(f"{pod_name}-{pod_id}")
        eps = data.get("episodes", []) or []
        if excluded_guids:
            eps = [ep for ep in eps if str(ep.get("guid", "")) not in excluded_guids]
        payload = {
            "podcast": {
                "id": pod_id,
                "name": pod_name or None,
                "artistName": pod.get("artistName"),
                "artworkUrl": artwork,
                "artworkUrl100": pod.get("artworkUrl100") or artwork,
                "slug": ascii_slug(str(pod_name)) or "pod",
                "genres": pod.get("genres", []) or [],
            },
            "feed": feed or None,
            "appleUrl": pod.get("url"),
            "country": country,
            "title": data.get("title"),
            "episodes": eps,
            "image": data.get("image"),
            "description": data.get("description", ""),
        }
        path = episode_data_path(out_dir, slug, country)
        # Transitional compatibility write for Hugo/current-export. Global RSS
        # canonical and feed state are written alongside this file.
        dump_json(path, payload)
        if feed:
            record_feed_payload(country, pod, feed, payload)
        local_written.append(path)
        if made_request and delay_sec > 0:
            time.sleep(delay_sec)
        return local_written

    if max_workers == 1:
        for pod in pods:
            written.extend(process_pod(pod))
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {executor.submit(process_pod, pod): pod for pod in pods}
            for future in concurrent.futures.as_completed(futures):
                pod = futures[future]
                try:
                    written.extend(future.result())
                except Exception as exc:
                    log(f"[feeds] ERROR processing {pod.get('id', '?')}: {exc}")
    return written
