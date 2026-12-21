from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .charts import update_charts
from .changes import site_change_log_path
from .config import load_settings
from .feeds import update_feeds_from_charts
from .identity import podcast_uid_for_feed_url
from .site_archive import site_slug_for_podcast, sync_current_site_to_new_archive
from .utils import ascii_slug, episode_data_path, slugify

ARCHIVE_DIR = Path("data") / "archive"
DEFAULT_RAW_RETENTION = 10


@dataclass
class ArchiveEntry:
    entity_type: str
    entity_id: str
    status: str
    canonical_path: str | None = None
    raw_path: str | None = None
    diff: list[dict[str, Any]] = field(default_factory=list)
    reason: str | None = None
    error: str | None = None


@dataclass
class ArchiveResult:
    country: str
    run_id: str
    entries: list[ArchiveEntry]
    change_log: Path
    errors: list[dict[str, str]] = field(default_factory=list)


@dataclass
class CurrentExportResult:
    country: str
    charts: int = 0
    genres: int = 0
    subgenres: int = 0
    podcasts: int = 0
    paths: list[Path] = field(default_factory=list)


def make_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def archive_root() -> Path:
    return Path.cwd() / ARCHIVE_DIR


def canonical_country_dir(country: str) -> Path:
    return archive_root() / "canonical" / country


def raw_run_dir(country: str, run_id: str) -> Path:
    return archive_root() / "raw" / country / run_id


def changes_country_dir(country: str) -> Path:
    return archive_root() / "changes" / country


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:
        return None


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _copy_file(src: Path, dst: Path) -> Path | None:
    if not src.exists():
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst


def _json_for_compare(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): _json_for_compare(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
            if k not in {"updated_at", "archive_meta"}
        }
    if isinstance(value, list):
        return [_json_for_compare(v) for v in value]
    return value


def _list_key(items: list[Any]) -> str | None:
    keys: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            return None
        if item.get("guid"):
            keys.add("guid")
        elif item.get("id"):
            keys.add("id")
        else:
            return None
    return keys.pop() if len(keys) == 1 else None


def _diff_json(old: Any, new: Any, path: str = "") -> list[dict[str, Any]]:
    old_cmp = _json_for_compare(old)
    new_cmp = _json_for_compare(new)
    if old_cmp == new_cmp:
        return []
    if isinstance(old_cmp, dict) and isinstance(new_cmp, dict):
        out: list[dict[str, Any]] = []
        keys = sorted(set(old_cmp.keys()) | set(new_cmp.keys()))
        for key in keys:
            child_path = f"{path}/{key}" if path else f"/{key}"
            if key not in old_cmp:
                out.append({"path": child_path, "type": "created", "after": new_cmp[key]})
            elif key not in new_cmp:
                out.append({"path": child_path, "type": "removed", "before": old_cmp[key]})
            else:
                out.extend(_diff_json(old_cmp[key], new_cmp[key], child_path))
        return out
    if isinstance(old_cmp, list) and isinstance(new_cmp, list):
        key = _list_key(old_cmp) or _list_key(new_cmp)
        if key:
            out = []
            old_map = {str(item.get(key)): item for item in old_cmp if isinstance(item, dict)}
            new_map = {str(item.get(key)): item for item in new_cmp if isinstance(item, dict)}
            for item_id in sorted(set(old_map.keys()) | set(new_map.keys())):
                child_path = f"{path}/{item_id}" if path else f"/{item_id}"
                if item_id not in old_map:
                    out.append({"path": child_path, "type": "created", "after": new_map[item_id]})
                elif item_id not in new_map:
                    out.append({"path": child_path, "type": "removed", "before": old_map[item_id]})
                else:
                    out.extend(_diff_json(old_map[item_id], new_map[item_id], child_path))
            return out
    return [{"path": path or "/", "type": "updated", "before": old_cmp, "after": new_cmp}]


def _should_keep_previous(
    *, entity_type: str, previous: dict[str, Any] | None, incoming: dict[str, Any] | None
) -> tuple[bool, str | None]:
    if incoming is None:
        return previous is not None, "missing_current_payload"
    if entity_type != "podcast" or not previous:
        return False, None
    old_eps = previous.get("episodes")
    new_eps = incoming.get("episodes")
    if isinstance(old_eps, list) and old_eps and isinstance(new_eps, list) and not new_eps:
        return True, "incoming_episode_list_empty"
    return False, None


def _promote_json(
    *,
    entity_type: str,
    entity_id: str,
    current_path: Path | None,
    canonical_path: Path,
    raw_path: Path | None,
) -> ArchiveEntry:
    previous = _read_json(canonical_path)
    incoming = _read_json(current_path) if current_path else None
    keep_previous, reason = _should_keep_previous(
        entity_type=entity_type, previous=previous, incoming=incoming
    )
    if keep_previous:
        return ArchiveEntry(
            entity_type=entity_type,
            entity_id=entity_id,
            status="fallback",
            canonical_path=str(canonical_path),
            raw_path=str(raw_path) if raw_path else None,
            reason=reason,
        )
    if incoming is None:
        return ArchiveEntry(
            entity_type=entity_type,
            entity_id=entity_id,
            status="error",
            canonical_path=str(canonical_path) if previous else None,
            raw_path=str(raw_path) if raw_path else None,
            error=reason or "missing_current_payload",
        )
    diff = _diff_json(previous, incoming) if previous is not None else []
    if previous is None:
        status = "created"
    elif diff:
        status = "updated"
    else:
        status = "unchanged"
    if status in {"created", "updated"}:
        _write_json(canonical_path, incoming)
    elif not canonical_path.exists():
        _write_json(canonical_path, incoming)
    return ArchiveEntry(
        entity_type=entity_type,
        entity_id=entity_id,
        status=status,
        canonical_path=str(canonical_path),
        raw_path=str(raw_path) if raw_path else None,
        diff=diff,
    )


def _write_change_log(
    *, country: str, run_id: str, entries: list[ArchiveEntry], errors: list[dict[str, str]]
) -> Path:
    summary: dict[str, int] = {
        "created": 0,
        "updated": 0,
        "unchanged": 0,
        "fallback": 0,
        "error": 0,
    }
    for entry in entries:
        summary[entry.status] = summary.get(entry.status, 0) + 1
    path = changes_country_dir(country) / f"{run_id}.json"
    payload = {
        "country": country,
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "summary": summary,
        "errors": errors,
        "entities": [
            {
                "type": e.entity_type,
                "id": e.entity_id,
                "status": e.status,
                "canonical_path": e.canonical_path,
                "raw_path": e.raw_path,
                "reason": e.reason,
                "error": e.error,
                "diff": e.diff,
            }
            for e in entries
        ],
    }
    _write_json(path, payload)
    site_payload = dict(payload)
    site_payload["site_key"] = country
    site_payload["scope"] = f"site:{country}"
    _write_json(site_change_log_path(country, run_id), site_payload)
    return path


def _prune_raw(country: str, keep: int) -> None:
    if keep <= 0:
        return
    root = archive_root() / "raw" / country
    if not root.exists():
        return
    runs = sorted([p for p in root.iterdir() if p.is_dir()], key=lambda p: p.name)
    for old in runs[:-keep]:
        shutil.rmtree(old, ignore_errors=True)


def _copy_raw_current(country: str, run_id: str) -> dict[str, Path]:
    settings = load_settings()
    raw = raw_run_dir(country, run_id)
    copied: dict[str, Path] = {}
    chart_src = settings.site_dir / "data" / "charts" / f"{country}.json"
    chart_dst = raw / "charts" / f"{country}.json"
    if _copy_file(chart_src, chart_dst):
        copied["chart"] = chart_dst
    genre_dir = settings.site_dir / "data" / "charts" / "genres" / country
    if genre_dir.exists():
        for src in sorted(genre_dir.glob("*.json")):
            dst = raw / "charts" / "genres" / src.name
            if _copy_file(src, dst):
                copied[f"genre:{src.stem}"] = dst
    subgenre_dir = settings.site_dir / "data" / "charts" / "subgenres" / country
    if subgenre_dir.exists():
        for src in sorted(subgenre_dir.rglob("*.json")):
            rel = src.relative_to(subgenre_dir)
            dst = raw / "charts" / "subgenres" / rel
            if _copy_file(src, dst):
                copied[f"subgenre:{rel.with_suffix('').as_posix()}"] = dst
    ep_dir = settings.site_dir / "data" / "episodes"
    if ep_dir.exists():
        for src in sorted(ep_dir.glob("*.json")):
            data = _read_json(src)
            if not data or str(data.get("country", "")) != country:
                continue
            podcast = data.get("podcast", {}) or {}
            pid = str(podcast.get("id", src.stem))
            dst = raw / "podcasts" / src.name
            if _copy_file(src, dst):
                copied[f"podcast:{pid}"] = dst
    rss_dir = settings.site_dir / "cache" / "rss" / country
    if rss_dir.exists():
        for src in sorted(rss_dir.glob("*.xml")):
            dst = raw / "rss" / src.name
            if _copy_file(src, dst):
                copied[f"rss:{src.stem}"] = dst
    return copied


def promote_current_to_canonical(country: str, run_id: str) -> list[ArchiveEntry]:
    settings = load_settings()
    copied = _copy_raw_current(country, run_id)
    canonical = canonical_country_dir(country)
    entries: list[ArchiveEntry] = []
    chart_current = settings.site_dir / "data" / "charts" / f"{country}.json"
    entries.append(
        _promote_json(
            entity_type="chart",
            entity_id=country,
            current_path=chart_current,
            canonical_path=canonical / "charts.json",
            raw_path=copied.get("chart"),
        )
    )
    genre_dir = settings.site_dir / "data" / "charts" / "genres" / country
    if genre_dir.exists():
        for src in sorted(genre_dir.glob("*.json")):
            entries.append(
                _promote_json(
                    entity_type="genre",
                    entity_id=src.stem,
                    current_path=src,
                    canonical_path=canonical / "genres" / src.name,
                    raw_path=copied.get(f"genre:{src.stem}"),
                )
            )
    subgenre_dir = settings.site_dir / "data" / "charts" / "subgenres" / country
    if subgenre_dir.exists():
        for src in sorted(subgenre_dir.rglob("*.json")):
            rel = src.relative_to(subgenre_dir)
            entity_id = rel.with_suffix("").as_posix()
            entries.append(
                _promote_json(
                    entity_type="subgenre",
                    entity_id=entity_id,
                    current_path=src,
                    canonical_path=canonical / "subgenres" / rel,
                    raw_path=copied.get(f"subgenre:{entity_id}"),
                )
            )
    ep_dir = settings.site_dir / "data" / "episodes"
    if ep_dir.exists():
        for src in sorted(ep_dir.glob("*.json")):
            data = _read_json(src)
            if not data or str(data.get("country", "")) != country:
                continue
            podcast = data.get("podcast", {}) or {}
            pid = str(podcast.get("id", src.stem))
            entries.append(
                _promote_json(
                    entity_type="podcast",
                    entity_id=pid,
                    current_path=src,
                    canonical_path=canonical / "podcasts" / f"{pid}.json",
                    raw_path=copied.get(f"podcast:{pid}"),
                )
            )
    return entries


def update_archive(
    *,
    country: str = "se",
    chart_limit: int = 100,
    genre_limit: int = 10,
    per_podcast: int | None = 0,
    run_id: str | None = None,
    raw_retention: int = DEFAULT_RAW_RETENTION,
    fetch: bool = True,
    genres: list[str] | None = None,
    subgenres: list[str] | None = None,
    include_subgenres: bool = False,
    merge_existing: bool = False,
) -> ArchiveResult:
    run = run_id or make_run_id()
    errors: list[dict[str, str]] = []
    entries: list[ArchiveEntry] = []
    chart_failed = False
    if fetch:
        try:
            chart_result = update_charts(
                country=country,
                limit=chart_limit,
                genre_limit=genre_limit,
                genres=genres,
                subgenres=subgenres,
                include_subgenres=include_subgenres,
                merge_existing=merge_existing,
            )
        except Exception as exc:
            chart_failed = True
            errors.append({"step": "charts", "error": str(exc)})
        if not chart_failed:
            try:
                feed_scope = None
                if genres or subgenres or merge_existing:
                    feed_scope = chart_result.touched_podcast_ids if chart_result.changed else []
                update_feeds_from_charts(
                    country=country,
                    per_podcast=per_podcast,
                    podcast_ids=feed_scope,
                )
            except Exception as exc:
                errors.append({"step": "feeds", "error": str(exc)})
    if chart_failed:
        canonical = canonical_country_dir(country)
        if (canonical / "charts.json").exists():
            entries.append(
                ArchiveEntry(
                    entity_type="chart",
                    entity_id=country,
                    status="fallback",
                    canonical_path=str(canonical / "charts.json"),
                    reason="charts_fetch_failed",
                )
            )
        else:
            entries.append(
                ArchiveEntry(
                    entity_type="chart",
                    entity_id=country,
                    status="error",
                    error="charts_fetch_failed_without_canonical",
                )
            )
    else:
        entries.extend(promote_current_to_canonical(country, run))
        sync_current_site_to_new_archive(country)
    _prune_raw(country, raw_retention)
    log = _write_change_log(country=country, run_id=run, entries=entries, errors=errors)
    return ArchiveResult(
        country=country, run_id=run, entries=entries, change_log=log, errors=errors
    )


def _episode_export_slug(data: dict[str, Any]) -> str:
    podcast = data.get("podcast", {}) or {}
    pid = str(podcast.get("id", "")).strip()
    name = str(podcast.get("name", "")).strip()
    slug = slugify(f"{name}-{pid}") if pid else slugify(name)
    return slug or "podcast"


def _with_current_site_metadata(data: dict[str, Any], country: str) -> dict[str, Any]:
    payload = dict(data)
    podcast = dict(payload.get("podcast", {}) or {})
    feed = str(payload.get("feed") or podcast.get("feedUrl") or "").strip()
    site_slug = (
        str(payload.get("site_slug") or podcast.get("site_slug") or "").strip()
        or str(site_slug_for_podcast(podcast) or "").strip()
    )
    if site_slug:
        payload["site_slug"] = site_slug
        podcast["site_slug"] = site_slug
        payload["api_url"] = f"/api/{country}/podcasts/{site_slug}/episodes.json"
    if feed:
        podcast_uid = podcast_uid_for_feed_url(feed)
        payload["podcast_uid"] = podcast_uid
        podcast["podcast_uid"] = podcast_uid
    payload["podcast"] = podcast
    return payload


def _normalize_ids(values: list[str] | set[str] | None) -> set[str] | None:
    if values is None:
        return None
    return {str(value).strip() for value in values if str(value).strip()}


def _genre_file_names(country: str, genres: list[str] | None) -> set[str] | None:
    if genres is None:
        return None
    names = {ascii_slug(str(genre)) for genre in genres if ascii_slug(str(genre))}
    canonical = canonical_country_dir(country) / "genres"
    for path in sorted(canonical.glob("*.json")) if canonical.exists() else []:
        data = _read_json(path)
        genre = str((data or {}).get("genre") or path.stem)
        if ascii_slug(genre) in names:
            names.add(path.stem)
    return names


def _subgenre_file_paths(country: str, subgenres: list[str] | None) -> set[str] | None:
    if subgenres is None:
        return None
    names = {
        "/".join(ascii_slug(part) for part in str(value).strip("/").split("/") if ascii_slug(part))
        for value in subgenres
        if str(value).strip("/")
    }
    names = {name for name in names if "/" in name}
    canonical = canonical_country_dir(country) / "subgenres"
    for path in sorted(canonical.rglob("*.json")) if canonical.exists() else []:
        rel = path.relative_to(canonical).with_suffix("").as_posix()
        data = _read_json(path) or {}
        keys = {
            rel,
            str(data.get("category_path") or "").strip("/"),
            "/".join(
                item
                for item in [
                    ascii_slug(str(data.get("genre") or "")),
                    ascii_slug(str(data.get("subgenre") or "")),
                ]
                if item
            ),
            "/".join(
                item
                for item in [
                    str(data.get("genre_slug") or "").strip("/"),
                    str(data.get("subgenre_slug") or "").strip("/"),
                ]
                if item
            ),
        }
        if names.intersection(key for key in keys if key):
            names.add(rel)
    return {f"{name}.json" for name in names}


def _clear_current_country(country: str) -> None:
    settings = load_settings()
    chart_file = settings.site_dir / "data" / "charts" / f"{country}.json"
    if chart_file.exists():
        chart_file.unlink()
    genre_dir = settings.site_dir / "data" / "charts" / "genres" / country
    if genre_dir.exists():
        shutil.rmtree(genre_dir)
    subgenre_dir = settings.site_dir / "data" / "charts" / "subgenres" / country
    if subgenre_dir.exists():
        shutil.rmtree(subgenre_dir)
    ep_dir = settings.site_dir / "data" / "episodes"
    if ep_dir.exists():
        for jf in sorted(ep_dir.glob("*.json")):
            data = _read_json(jf)
            if data and str(data.get("country", "")) == country:
                jf.unlink()


def export_current(
    country: str = "se",
    *,
    clean: bool = True,
    genres: list[str] | None = None,
    subgenres: list[str] | None = None,
    podcast_ids: list[str] | set[str] | None = None,
) -> CurrentExportResult:
    settings = load_settings()
    canonical = canonical_country_dir(country)
    charts = _read_json(canonical / "charts.json")
    if charts is None:
        raise SystemExit(f"No canonical charts found for {country}: {canonical / 'charts.json'}")
    scoped = genres is not None or subgenres is not None or podcast_ids is not None
    if clean and not scoped:
        _clear_current_country(country)
    result = CurrentExportResult(country=country)
    chart_out = settings.site_dir / "data" / "charts" / f"{country}.json"
    _write_json(chart_out, charts)
    result.charts = 1
    result.paths.append(chart_out)
    genre_names = _genre_file_names(country, genres)
    genres_dir = canonical / "genres"
    if genres_dir.exists():
        for src in sorted(genres_dir.glob("*.json")):
            if genre_names is not None and src.stem not in genre_names:
                continue
            data = _read_json(src)
            if data is None:
                continue
            out = settings.site_dir / "data" / "charts" / "genres" / country / src.name
            _write_json(out, data)
            result.genres += 1
            result.paths.append(out)
    subgenre_names = _subgenre_file_paths(country, subgenres)
    subgenres_dir = canonical / "subgenres"
    if subgenres_dir.exists():
        for src in sorted(subgenres_dir.rglob("*.json")):
            rel = src.relative_to(subgenres_dir)
            if subgenre_names is not None and rel.as_posix() not in subgenre_names:
                continue
            data = _read_json(src)
            if data is None:
                continue
            out = settings.site_dir / "data" / "charts" / "subgenres" / country / rel
            _write_json(out, data)
            result.subgenres += 1
            result.paths.append(out)
    wanted_podcast_ids = _normalize_ids(podcast_ids)
    podcasts_dir = canonical / "podcasts"
    if podcasts_dir.exists():
        for src in sorted(podcasts_dir.glob("*.json")):
            data = _read_json(src)
            if data is None:
                continue
            if str(data.get("country", "")) != country:
                continue
            podcast = data.get("podcast", {}) or {}
            pid = str(podcast.get("id") or src.stem).strip()
            if wanted_podcast_ids is not None and pid not in wanted_podcast_ids:
                continue
            data = _with_current_site_metadata(data, country)
            out = episode_data_path(
                settings.site_dir / "data" / "episodes", _episode_export_slug(data), country
            )
            _write_json(out, data)
            result.podcasts += 1
            result.paths.append(out)
    sync_current_site_to_new_archive(country)
    return result


def canonical_podcast_path(country: str, podcast_id: str) -> Path:
    return canonical_country_dir(country) / "podcasts" / f"{podcast_id}.json"


def canonical_genre_path(country: str, genre_name: str) -> Path:
    return canonical_country_dir(country) / "genres" / f"{ascii_slug(genre_name)}.json"


def canonical_subgenre_path(country: str, category_path: str) -> Path:
    parts = [ascii_slug(part) for part in category_path.strip("/").split("/") if ascii_slug(part)]
    return canonical_country_dir(country) / "subgenres" / Path(*parts).with_suffix(".json")
