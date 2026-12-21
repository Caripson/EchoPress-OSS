from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .file_state import atomic_write_json, read_json, write_feed_state
from .identity import (
    feed_hash_for_url,
    normalize_feed_url,
    podcast_uid_for_feed_url,
    shard_for_id,
)
from .sites import load_site, site_key_from_args
from .utils import ascii_slug

_LOCK = threading.Lock()


def _root(root: Path | None = None) -> Path:
    return (root or Path.cwd()).resolve()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def global_podcast_path(podcast_uid: str, *, root: Path | None = None) -> Path:
    return (
        _root(root)
        / "data"
        / "archive"
        / "canonical"
        / "podcasts"
        / shard_for_id(podcast_uid)
        / f"{podcast_uid}.json"
    )


def global_episodes_dir(podcast_uid: str, *, root: Path | None = None) -> Path:
    return (
        _root(root)
        / "data"
        / "archive"
        / "canonical"
        / "episodes"
        / shard_for_id(podcast_uid)
        / podcast_uid
    )


def site_slug_for_podcast(
    pod_or_site_key: dict[str, Any] | str,
    podcast_uid: str | None = None,
    *,
    fallback: str = "podcast",
    root: Path | None = None,
) -> str | None:
    if isinstance(pod_or_site_key, str):
        return site_slug_for_podcast_uid(pod_or_site_key, str(podcast_uid or ""), root=root)
    pod = pod_or_site_key
    apple_id = str(pod.get("id") or pod.get("collectionId") or "").strip()
    name = str(pod.get("name") or pod.get("title") or pod.get("collectionName") or "").strip()
    base = f"{name}-{apple_id}" if apple_id else name
    return ascii_slug(base) or ascii_slug(str(pod.get("slug") or "")) or fallback


def _read_index(path: Path, default: Any) -> Any:
    data = read_json(path, default=default)
    return data if data is not None else default


def _update_global_indexes(
    *,
    root: Path,
    site_key: str,
    storefront: str,
    podcast_uid: str,
    feed_hash: str,
    apple_id: str | None,
    site_slug: str,
    title: str,
    feed_url: str,
) -> None:
    idx_root = root / "data" / "indexes" / "global"
    idx_root.mkdir(parents=True, exist_ok=True)

    by_feed = _read_index(idx_root / "podcast_by_feed_hash.json", {})
    by_feed[feed_hash] = podcast_uid
    atomic_write_json(idx_root / "podcast_by_feed_hash.json", by_feed)

    if apple_id:
        by_apple = _read_index(idx_root / "podcast_by_apple_id.json", {})
        by_apple[f"{storefront}:{apple_id}"] = podcast_uid
        atomic_write_json(idx_root / "podcast_by_apple_id.json", by_apple)

    podcast_sites = _read_index(idx_root / "podcast_sites.json", {})
    sites = set(podcast_sites.get(podcast_uid, []) or [])
    sites.add(site_key)
    podcast_sites[podcast_uid] = sorted(sites)
    atomic_write_json(idx_root / "podcast_sites.json", podcast_sites)

    catalog = idx_root / "podcast_catalog.jsonl"
    seen = False
    if catalog.exists():
        needle = f'"podcast_uid": "{podcast_uid}"'
        try:
            seen = needle in catalog.read_text(encoding="utf-8")
        except Exception:
            seen = False
    if not seen:
        with catalog.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "podcast_uid": podcast_uid,
                        "feed_hash": feed_hash,
                        "feed_url": feed_url,
                        "first_site_key": site_key,
                        "first_site_slug": site_slug,
                        "title": title,
                        "created_at": _now(),
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
                + "\n"
            )


def _update_site_indexes(
    *,
    root: Path,
    site_key: str,
    site_slug: str,
    pod_slug: str,
    podcast_uid: str | None,
    apple_id: str | None,
    feed_url: str | None,
    title: str,
    visible: bool,
) -> None:
    idx_root = root / "data" / "indexes" / "sites" / site_key
    idx_root.mkdir(parents=True, exist_ok=True)

    by_slug = _read_index(idx_root / "podcast_by_slug.json", {})
    by_slug[site_slug] = {
        "apple_collection_id": apple_id,
        "pod_slug": pod_slug,
        "podcast_uid": podcast_uid,
        "site_slug": site_slug,
    }
    atomic_write_json(idx_root / "podcast_by_slug.json", by_slug)

    membership = _read_index(
        idx_root / "podcast_membership.json",
        {"schema_version": 1, "site_key": site_key, "podcasts": []},
    )
    rows = {
        str(row.get("site_slug")): row
        for row in (membership.get("podcasts", []) or [])
        if isinstance(row, dict) and row.get("site_slug")
    }
    rows[site_slug] = {
        "apple_collection_id": apple_id,
        "feed_url": feed_url,
        "pod_slug": pod_slug,
        "podcast_uid": podcast_uid,
        "site_slug": site_slug,
        "title": title,
        "visible": bool(visible),
    }
    membership["podcasts"] = [rows[k] for k in sorted(rows)]
    membership["updated_at"] = _now()
    atomic_write_json(idx_root / "podcast_membership.json", membership)


def rebuild_site_indexes_from_refs(site_key: str, *, root: Path | None = None) -> None:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    refs_root = root_path / "data" / "archive" / "canonical" / "sites" / key
    if not refs_root.exists():
        return
    for path in sorted(refs_root.rglob("*.json")):
        data = read_json(path, default=None)
        if not isinstance(data, dict):
            continue
        site_slug = str(data.get("site_slug") or "").strip()
        if not site_slug:
            continue
        _update_site_indexes(
            root=root_path,
            site_key=key,
            site_slug=site_slug,
            pod_slug=str(data.get("pod_slug") or "").strip()
            or ascii_slug(str(data.get("title") or ""))
            or "pod",
            podcast_uid=str(data.get("podcast_uid") or "").strip() or None,
            apple_id=str(data.get("apple_collection_id") or "").strip() or None,
            feed_url=str(data.get("feed_url") or "").strip() or None,
            title=str(data.get("title") or ""),
            visible=bool(data.get("visible", True)),
        )


def site_membership(site_key: str, *, root: Path | None = None) -> list[dict[str, Any]]:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    path = root_path / "data" / "indexes" / "sites" / key / "podcast_membership.json"
    data = read_json(path, default=None)
    if not isinstance(data, dict):
        rebuild_site_indexes_from_refs(key, root=root_path)
        data = read_json(path, default={}) or {}
    rows = data.get("podcasts", []) if isinstance(data, dict) else []
    return [row for row in rows if isinstance(row, dict)]


def podcast_sites(podcast_uid: str, *, root: Path | None = None) -> list[str]:
    root_path = _root(root)
    uid = str(podcast_uid or "").strip()
    path = root_path / "data" / "indexes" / "global" / "podcast_sites.json"
    data = read_json(path, default={}) or {}
    sites = data.get(uid, []) if isinstance(data, dict) else []
    if sites:
        return sorted(str(site) for site in sites)
    found: list[str] = []
    sites_root = root_path / "data" / "indexes" / "sites"
    if sites_root.exists():
        for site_dir in sorted(sites_root.iterdir()):
            if not site_dir.is_dir():
                continue
            if site_slug_for_podcast_uid(site_dir.name, uid, root=root_path):
                found.append(site_dir.name)
    return found


def site_slug_for_podcast_uid(
    site_key: str,
    podcast_uid: str,
    *,
    root: Path | None = None,
) -> str | None:
    uid = str(podcast_uid or "").strip()
    if not uid:
        return None
    for row in site_membership(site_key, root=root):
        if str(row.get("podcast_uid") or "") == uid:
            slug = str(row.get("site_slug") or "").strip()
            return slug or None
    return None


def podcast_uid_for_site_slug(
    site_key: str,
    site_slug: str,
    *,
    root: Path | None = None,
) -> str | None:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    slug = str(site_slug or "").strip()
    if not slug:
        return None
    path = root_path / "data" / "indexes" / "sites" / key / "podcast_by_slug.json"
    data = read_json(path, default=None)
    if not isinstance(data, dict):
        rebuild_site_indexes_from_refs(key, root=root_path)
        data = read_json(path, default={}) or {}
    row = data.get(slug) if isinstance(data, dict) else None
    if isinstance(row, dict):
        uid = str(row.get("podcast_uid") or "").strip()
        return uid or None
    return None


def _write_site_ref(
    *,
    root: Path,
    site_key: str,
    ref: dict[str, Any],
    podcast_uid: str | None,
    site_slug: str,
) -> Path:
    if podcast_uid:
        path = (
            root
            / "data"
            / "archive"
            / "canonical"
            / "sites"
            / site_key
            / "podcast_refs"
            / shard_for_id(podcast_uid)
            / f"{podcast_uid}.json"
        )
    else:
        path = (
            root
            / "data"
            / "archive"
            / "canonical"
            / "sites"
            / site_key
            / "unresolved"
            / f"{site_slug}.json"
        )
    prev = read_json(path, default={}) or {}
    payload = dict(prev)
    payload.update(ref)
    payload.setdefault("created_at", _now())
    payload["updated_at"] = _now()
    atomic_write_json(path, payload)
    return path


def _chart_observed_at(payload: dict[str, Any]) -> str:
    observed = str(payload.get("updated_at") or payload.get("observed_at") or "").strip()
    return observed or _now()


def _chart_series_key(chart: str, genre: str | None) -> str:
    chart_key = ascii_slug(str(chart or "top")) or "top"
    genre_name = str(genre or "").strip()
    if chart_key == "genre" or genre_name:
        genre_key = ascii_slug(genre_name or chart_key) or "genre"
        return f"genre:{genre_key}"
    return chart_key


def _history_point(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if value is not None and value != ""}


def _upsert_history_point(
    points: list[dict[str, Any]],
    point: dict[str, Any],
) -> list[dict[str, Any]]:
    point_key = str(point.get("date") or point.get("observed_at") or "")
    merged: list[dict[str, Any]] = []
    replaced = False
    for existing in points:
        if not isinstance(existing, dict):
            continue
        existing_key = str(existing.get("date") or existing.get("observed_at") or "")
        if existing_key == point_key:
            if not replaced:
                merged.append(point)
                replaced = True
            continue
        else:
            merged.append(existing)
    if not replaced:
        merged.append(point)
    return sorted(merged, key=lambda item: str(item.get("observed_at") or ""))


def _record_chart_history(
    *,
    root: Path,
    site_key: str,
    pod: dict[str, Any],
    rec: dict[str, Any],
    chart: str,
    genre: str | None,
    rank: int,
    observed_at: str,
) -> None:
    site_slug = str(rec.get("site_slug") or site_slug_for_podcast(pod)).strip()
    if not site_slug:
        return
    podcast_uid = str(rec.get("podcast_uid") or "").strip() or None
    apple_id = str(pod.get("id") or pod.get("collectionId") or "").strip() or None
    title = str(pod.get("name") or pod.get("title") or pod.get("collectionName") or "")
    artist = str(pod.get("artistName") or pod.get("artist") or "")
    genre_name = str(genre or "").strip() or None
    series_key = _chart_series_key(chart, genre_name)
    point = _history_point(
        {
            "observed_at": observed_at,
            "date": observed_at[:10] if len(observed_at) >= 10 else observed_at,
            "rank": int(rank),
            "chart": str(chart or "top"),
            "genre": genre_name,
            "genre_slug": ascii_slug(genre_name) if genre_name else None,
            "apple_collection_id": apple_id,
            "site_slug": site_slug,
        }
    )

    with _LOCK:
        history_path = (
            root / "data" / "indexes" / "sites" / site_key / "chart_history" / f"{site_slug}.json"
        )
        history = read_json(history_path, default={}) or {}
        series = history.get("series")
        if not isinstance(series, dict):
            series = {}
        current_points = series.get(series_key)
        if not isinstance(current_points, list):
            current_points = []
        series[series_key] = _upsert_history_point(current_points, point)

        series_meta = history.get("series_meta")
        if not isinstance(series_meta, dict):
            series_meta = {}
        series_meta[series_key] = _history_point(
            {
                "chart": str(chart or "top"),
                "genre": genre_name,
                "genre_slug": ascii_slug(genre_name) if genre_name else None,
                "label": genre_name or str(chart or "top"),
            }
        )

        latest = {
            key: values[-1] for key, values in series.items() if isinstance(values, list) and values
        }
        payload = {
            "schema_version": 1,
            "site_key": site_key,
            "site_slug": site_slug,
            "podcast_uid": podcast_uid,
            "apple_collection_id": apple_id,
            "title": title,
            "artistName": artist,
            "series_meta": series_meta,
            "series": series,
            "latest": latest,
            "updated_at": _now(),
        }
        atomic_write_json(history_path, payload)

        public_path = root / "site" / "data" / "chart_history" / site_key / f"{site_slug}.json"
        atomic_write_json(public_path, payload)


def record_site_podcast(
    site_key: str,
    pod: dict[str, Any],
    *,
    feed_url: str | None = None,
    chart: str | None = None,
    genre: str | None = None,
    rank: int | None = None,
    visible: bool = True,
    root: Path | None = None,
) -> dict[str, Any]:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    site = load_site(key, root=root_path)
    storefront = site.apple_storefront
    apple_id = str(pod.get("id") or pod.get("collectionId") or "").strip() or None
    title = str(pod.get("name") or pod.get("title") or pod.get("collectionName") or "")
    artist = str(pod.get("artistName") or pod.get("artist") or "")
    feed = str(feed_url or pod.get("feedUrl") or pod.get("feed") or "").strip()
    site_slug = site_slug_for_podcast(pod)
    pod_slug = ascii_slug(str(pod.get("slug") or title)) or "pod"

    podcast_uid: str | None = None
    feed_hash: str | None = None
    normalized_feed_url: str | None = None

    with _LOCK:
        if feed:
            normalized_feed_url = normalize_feed_url(feed)
            feed_hash = feed_hash_for_url(feed)
            podcast_uid = podcast_uid_for_feed_url(feed)
            canonical_path = global_podcast_path(podcast_uid, root=root_path)
            current = read_json(canonical_path, default={}) or {}
            canonical = {
                "schema_version": 1,
                "podcast_uid": podcast_uid,
                "feed_url": feed,
                "normalized_feed_url": normalized_feed_url,
                "feed_hash": feed_hash,
                "title": current.get("title", ""),
                "artistName": current.get("artistName", ""),
                "description": current.get("description", ""),
                "image": current.get("image"),
                "artworkUrl": current.get("artworkUrl"),
                "artworkUrl100": current.get("artworkUrl100"),
                "created_at": current.get("created_at") or _now(),
                "updated_at": _now(),
            }
            atomic_write_json(canonical_path, canonical)
            _update_global_indexes(
                root=root_path,
                site_key=key,
                storefront=storefront,
                podcast_uid=podcast_uid,
                feed_hash=feed_hash,
                apple_id=apple_id,
                site_slug=site_slug,
                title=title,
                feed_url=feed,
            )

        ref = {
            "schema_version": 1,
            "site_key": key,
            "site_slug": site_slug,
            "pod_slug": pod_slug,
            "podcast_uid": podcast_uid,
            "identity_status": "resolved" if podcast_uid else "unresolved",
            "apple_storefront": storefront,
            "apple_collection_id": apple_id,
            "title": title,
            "artistName": artist,
            "feed_url": feed or None,
            "artworkUrl": pod.get("artworkUrl"),
            "artworkUrl100": pod.get("artworkUrl100"),
            "genres": pod.get("genres", []) or [],
            "chart": chart,
            "genre": genre,
            "rank": rank,
            "visible": bool(visible),
            "last_seen_at": _now(),
        }
        site_ref_path = _write_site_ref(
            root=root_path,
            site_key=key,
            ref=ref,
            podcast_uid=podcast_uid,
            site_slug=site_slug,
        )
        _update_site_indexes(
            root=root_path,
            site_key=key,
            site_slug=site_slug,
            pod_slug=pod_slug,
            podcast_uid=podcast_uid,
            apple_id=apple_id,
            feed_url=feed or None,
            title=title,
            visible=visible,
        )

    return {
        "podcast_uid": podcast_uid,
        "site_slug": site_slug,
        "pod_slug": pod_slug,
        "site_ref_path": site_ref_path,
        "feed_hash": feed_hash,
        "normalized_feed_url": normalized_feed_url,
    }


def record_chart_payload(
    site_key: str,
    payload: dict[str, Any],
    *,
    chart: str = "top",
    genre: str | None = None,
    root: Path | None = None,
) -> None:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    refs: list[dict[str, Any]] = []
    observed_at = _chart_observed_at(payload)
    chart_genre = genre or payload.get("genre")
    for idx, pod in enumerate(payload.get("podcasts", []) or [], start=1):
        if not isinstance(pod, dict):
            continue
        rank = int(pod.get("rank") or idx)
        rec = record_site_podcast(
            key, pod, chart=chart, genre=chart_genre, rank=rank, root=root_path
        )
        _record_chart_history(
            root=root_path,
            site_key=key,
            pod=pod,
            rec=rec,
            chart=chart,
            genre=str(chart_genre) if chart_genre else None,
            rank=rank,
            observed_at=observed_at,
        )
        refs.append(
            {
                "podcast_uid": rec.get("podcast_uid"),
                "site_slug": rec.get("site_slug"),
                "chart_history_key": rec.get("site_slug"),
                "rank": rank,
                "apple_collection_id": str(pod.get("id") or ""),
            }
        )
    idx_root = root_path / "data" / "indexes" / "sites" / key / "charts"
    name = ascii_slug(genre or str(payload.get("genre") or chart)) or chart
    atomic_write_json(
        idx_root / f"{name}.json",
        {
            "schema_version": 1,
            "site_key": key,
            "chart": chart,
            "genre": genre or payload.get("genre"),
            "updated_at": _now(),
            "podcasts": refs,
        },
    )


def record_feed_payload(
    site_key: str,
    pod: dict[str, Any],
    feed_url: str,
    payload: dict[str, Any],
    *,
    root: Path | None = None,
) -> dict[str, Any]:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    merged_pod = dict(pod)
    merged_pod["feedUrl"] = feed_url
    if payload.get("title") and not merged_pod.get("name"):
        merged_pod["name"] = payload.get("title")
    rec = record_site_podcast(key, merged_pod, feed_url=feed_url, root=root_path)
    podcast_uid = rec.get("podcast_uid")
    if not podcast_uid:
        return rec

    episodes_dir = global_episodes_dir(str(podcast_uid), root=root_path)
    episodes = list(payload.get("episodes", []) or [])
    latest = {
        "schema_version": 1,
        "podcast_uid": podcast_uid,
        "site_key": key,
        "site_slug": rec.get("site_slug"),
        "feed_url": feed_url,
        "normalized_feed_url": normalize_feed_url(feed_url),
        "title": payload.get("title") or merged_pod.get("name"),
        "description": payload.get("description", ""),
        "image": payload.get("image")
        or merged_pod.get("artworkUrl")
        or merged_pod.get("artworkUrl100"),
        "updated_at": _now(),
        "episodes": episodes,
    }
    atomic_write_json(episodes_dir / "latest.json", latest)

    old_index = read_json(episodes_dir / "episode_index.json", default={}) or {}
    new_index = dict(old_index)
    new_rows: list[dict[str, Any]] = []
    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        guid = str(ep.get("guid") or ep.get("link") or "").strip()
        if not guid:
            continue
        digest = hashlib.sha256(
            json.dumps(ep, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if guid not in old_index:
            new_rows.append(dict(ep))
        new_index[guid] = {
            "hash": digest,
            "title": ep.get("title"),
            "pub_date": ep.get("pub_date"),
            "updated_at": _now(),
        }
    atomic_write_json(episodes_dir / "episode_index.json", new_index)
    if new_rows:
        with (episodes_dir / "episodes.jsonl").open("a", encoding="utf-8") as fh:
            for ep in new_rows:
                row = dict(ep)
                row["podcast_uid"] = podcast_uid
                fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    canonical_path = global_podcast_path(str(podcast_uid), root=root_path)
    canonical = read_json(canonical_path, default={}) or {}
    canonical.update(
        {
            "title": payload.get("title") or canonical.get("title"),
            "description": payload.get("description", canonical.get("description", "")),
            "image": payload.get("image") or canonical.get("image"),
            "updated_at": _now(),
        }
    )
    atomic_write_json(canonical_path, canonical)
    return rec


def write_global_feed_state(
    podcast_uid: str,
    *,
    feed_url: str,
    site_key: str,
    state: dict[str, Any],
    root: Path | None = None,
) -> Path:
    current = dict(state)
    sites = set(current.get("sites", []) or [])
    sites.add(site_key_from_args(site_key))
    current.update(
        {
            "podcast_uid": podcast_uid,
            "feed_url": feed_url,
            "normalized_feed_url": normalize_feed_url(feed_url),
            "feed_hash": feed_hash_for_url(feed_url),
            "sites": sorted(sites),
        }
    )
    return write_feed_state(podcast_uid, current, root=root)


def sync_current_site_to_new_archive(site_key: str, *, root: Path | None = None) -> None:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    site_dir = root_path / "site"
    chart_path = site_dir / "data" / "charts" / f"{key}.json"
    chart = read_json(chart_path, default=None)
    if isinstance(chart, dict):
        record_chart_payload(key, chart, chart="top", root=root_path)
    genre_dir = site_dir / "data" / "charts" / "genres" / key
    if genre_dir.exists():
        for path in sorted(genre_dir.glob("*.json")):
            data = read_json(path, default=None)
            if isinstance(data, dict):
                record_chart_payload(
                    key,
                    data,
                    chart="genre",
                    genre=str(data.get("genre") or path.stem),
                    root=root_path,
                )
    episode_dir = site_dir / "data" / "episodes"
    if episode_dir.exists():
        for path in sorted(episode_dir.glob("*.json")):
            data = read_json(path, default=None)
            if not isinstance(data, dict) or str(data.get("country", "")) != key:
                continue
            feed = str(data.get("feed") or "").strip()
            if feed:
                record_feed_payload(key, data.get("podcast", {}) or {}, feed, data, root=root_path)


def sync_legacy_canonical_to_new_archive(site_key: str, *, root: Path | None = None) -> None:
    root_path = _root(root)
    key = site_key_from_args(site_key)
    legacy = root_path / "data" / "archive" / "canonical" / key
    chart = read_json(legacy / "charts.json", default=None)
    if isinstance(chart, dict):
        record_chart_payload(key, chart, chart="top", root=root_path)
    genre_dir = legacy / "genres"
    if genre_dir.exists():
        for path in sorted(genre_dir.glob("*.json")):
            data = read_json(path, default=None)
            if isinstance(data, dict):
                record_chart_payload(
                    key,
                    data,
                    chart="genre",
                    genre=str(data.get("genre") or path.stem),
                    root=root_path,
                )
    podcasts_dir = legacy / "podcasts"
    if podcasts_dir.exists():
        for path in sorted(podcasts_dir.glob("*.json")):
            data = read_json(path, default=None)
            if not isinstance(data, dict) or str(data.get("country", "")) != key:
                continue
            feed = str(data.get("feed") or "").strip()
            if feed:
                record_feed_payload(key, data.get("podcast", {}) or {}, feed, data, root=root_path)
