from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import os
import urllib.error as urlerr

from .config import load_settings
from .locale import get_locale
from .site_archive import record_chart_payload
from .taxonomy import (
    TaxonomyCategory,
    category_chart_path,
    category_payload,
    load_taxonomy_categories,
    resolve_taxonomy_filters,
)
from .utils import ascii_slug, dump_json, now_iso

ITUNES_TOP_URL = (
    "https://rss.applemarketingtools.com/api/v2/{country}/podcasts/top/{limit}/podcasts.json"
)
# Correct per-genre endpoint: pass genre as query param on the podcasts feed
# Per-genre by slug (Apple expects English slugs like 'comedy', 'technology')
ITUNES_TOP_GENRE_SLUG_URL = (
    "https://rss.applemarketingtools.com/api/v2/{country}/podcasts/top/{limit}/podcasts/{slug}.json"
)
ITUNES_LOOKUP_URL = "https://itunes.apple.com/lookup"
ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
ITUNES_RSS_TOP_GENRE_URL = (
    "https://itunes.apple.com/{country}/rss/toppodcasts/genre={genre}/limit={limit}/json"
)
MIN_SUBGENRE_PODCASTS = int(os.getenv("ECHOPRESS_MIN_SUBGENRE_PODCASTS", "15"))


@dataclass
class PodcastChartItem:
    rank: int
    id: str
    name: str
    artistName: str
    url: str
    artworkUrl100: str | None = None
    artworkUrl: str | None = None
    feedUrl: str | None = None
    genres: list[str] | None = None
    slug: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rank": self.rank,
            "id": self.id,
            "name": self.name,
            "artistName": self.artistName,
            "url": self.url,
            "artworkUrl100": self.artworkUrl100,
            "artworkUrl": self.artworkUrl,
            "feedUrl": self.feedUrl,
            "genres": self.genres or [],
            "slug": self.slug,
        }


@dataclass
class ChartUpdateResult:
    path: Path
    touched_podcast_ids: list[str]
    touched_genres: list[str]
    changed: bool
    changed_genres: list[str]
    scoped: bool
    touched_category_paths: list[str] = field(default_factory=list)
    changed_category_paths: list[str] = field(default_factory=list)


def _upscale_artwork(url: str | None, size: int = 1200) -> str | None:
    if not url:
        return None
    # Apple artwork URLs typically contain the size like 100x100, 300x300bb, or 300x300bb-85.
    import re

    pat = re.compile(r"(\d{2,4}x\d{2,4})(bb)?(-\d+)?", re.I)

    def repl(m: re.Match) -> str:
        bb = m.group(2) or ""
        qual = m.group(3) or ""
        return f"{size}x{size}{bb}{qual}"

    return pat.sub(repl, url)


def _http_get_json(url: str, timeout: float = 20.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "EchoPress/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def _safe_limit(requested: int, maximum: int = 200) -> int:
    try:
        n = int(requested)
    except Exception:
        n = 10
    if n < 1:
        n = 1
    if n > maximum:
        n = maximum
    return n


def fetch_top_podcasts(country: str = "se", limit: int = 10) -> list[PodcastChartItem]:
    # Apple's marketing RSS API typically caps at ~200 items. Clamp and fall back on errors.
    fallbacks = [200, 100, 50, 25, 10]
    lim = _safe_limit(limit)
    if lim not in fallbacks:
        fallbacks = [lim] + [n for n in fallbacks if n < lim]
    data: dict[str, Any] | None = None
    last_err: Exception | None = None
    for n in fallbacks:
        try:
            url = ITUNES_TOP_URL.format(country=country, limit=n)
            if os.getenv("ECHOPRESS_VERBOSE"):
                print(f"[charts] overall {country}: try limit={n} -> {url}")
            data = _http_get_json(url)
            break
        except (urlerr.HTTPError, urlerr.URLError, TimeoutError) as e:
            last_err = e
            time.sleep(0.2)
            continue
    if data is None:
        # Re-raise last error with context
        if last_err:
            raise last_err
        raise RuntimeError("Failed to fetch top podcasts: unknown error")
    items: list[PodcastChartItem] = []
    for idx, it in enumerate(data.get("feed", {}).get("results", []), start=1):
        items.append(
            PodcastChartItem(
                rank=idx,
                id=str(it.get("id")),
                name=str(it.get("name")),
                artistName=str(it.get("artistName")),
                url=str(it.get("url")),
                artworkUrl100=it.get("artworkUrl100"),
                artworkUrl=_upscale_artwork(it.get("artworkUrl100"), 600),
                genres=[g.get("name") for g in it.get("genres", []) if g.get("name")],
                slug=ascii_slug(str(it.get("name", ""))) or "pod",
            )
        )
    # Canonicalize genres to our Swedish label set
    _map = _load_genre_name_map(country)
    for it in items:
        it.genres = _canonicalize_genres(it.genres or [], country, _map)
    return items[:limit]


def fetch_top_podcasts_by_genre(
    country: str, genre_id: str | int, limit: int = 10
) -> list[PodcastChartItem]:
    """Fetch top podcasts for a specific Apple genre ID.

    The genre_id should be an Apple podcast genre numeric ID.
    """
    fallbacks = [200, 100, 50, 25, 10]
    lim = _safe_limit(limit)
    if lim not in fallbacks:
        fallbacks = [lim] + [n for n in fallbacks if n < lim]
    data: dict[str, Any] | None = None
    last_err: Exception | None = None
    for n in fallbacks:
        try:
            # This path intentionally only supports slug; numeric ID is handled via Search
            url = ""
            if os.getenv("ECHOPRESS_VERBOSE"):
                print(f"[charts] genre {country}:{genre_id}: using Search fallback only (no slug)")
            data = _http_get_json(url)
            break
        except (urlerr.HTTPError, urlerr.URLError, TimeoutError) as e:
            last_err = e
            time.sleep(0.2)
            continue
    if data is None:
        if last_err:
            raise last_err
        raise RuntimeError("Failed to fetch genre podcasts: unknown error")
    items: list[PodcastChartItem] = []
    for idx, it in enumerate(data.get("feed", {}).get("results", []), start=1):
        items.append(
            PodcastChartItem(
                rank=idx,
                id=str(it.get("id")),
                name=str(it.get("name")),
                artistName=str(it.get("artistName")),
                url=str(it.get("url")),
                artworkUrl100=it.get("artworkUrl100"),
                artworkUrl=_upscale_artwork(it.get("artworkUrl100"), 600),
                genres=[g.get("name") for g in it.get("genres", []) if g.get("name")],
                slug=ascii_slug(str(it.get("name", ""))) or "pod",
            )
        )
    _map = _load_genre_name_map(country)
    for it in items:
        it.genres = _canonicalize_genres(it.genres or [], country, _map)
    # Fallback: if Apple's marketing feed yields very few items, try iTunes Search API
    if len(items) < max(3, min(10, _safe_limit(limit))):
        try:
            # Try legacy iTunes RSS per-genre first
            extra = _itunes_rss_top_by_genre(country=country, genre_id=genre_id, limit=limit)
            if not extra:
                # Then search API
                extra = _itunes_search_by_genre(country=country, genre_id=genre_id, limit=limit)
            if extra:
                # De-dup by ID, preserve order (existing then extras)
                seen = {i.id for i in items}
                for e in extra:
                    if e.id not in seen:
                        items.append(e)
                        seen.add(e.id)
                if os.getenv("ECHOPRESS_VERBOSE"):
                    print(
                        f"[charts] genre {country}:{genre_id}: backfilled +{len(extra)} via RSS/Search"
                    )
        except Exception:
            pass
    return items[: _safe_limit(limit)]


def fetch_top_podcasts_by_genre_slug(
    country: str, slug: str, limit: int = 10
) -> list[PodcastChartItem]:
    fallbacks = [200, 100, 50, 25, 10]
    lim = _safe_limit(limit)
    if lim not in fallbacks:
        fallbacks = [lim] + [n for n in fallbacks if n < lim]
    data: dict[str, Any] | None = None
    last_err: Exception | None = None
    for n in fallbacks:
        try:
            url = ITUNES_TOP_GENRE_SLUG_URL.format(country=country, limit=n, slug=slug)
            if os.getenv("ECHOPRESS_VERBOSE"):
                print(f"[charts] genre {country}:{slug}: try limit={n} -> {url}")
            data = _http_get_json(url)
            break
        except (urlerr.HTTPError, urlerr.URLError, TimeoutError) as e:
            last_err = e
            time.sleep(0.2)
            continue
    if data is None:
        if last_err:
            raise last_err
        raise RuntimeError("Failed to fetch genre-slug podcasts: unknown error")
    items: list[PodcastChartItem] = []
    for idx, it in enumerate(data.get("feed", {}).get("results", []), start=1):
        items.append(
            PodcastChartItem(
                rank=idx,
                id=str(it.get("id")),
                name=str(it.get("name")),
                artistName=str(it.get("artistName")),
                url=str(it.get("url")),
                artworkUrl100=it.get("artworkUrl100"),
                artworkUrl=_upscale_artwork(it.get("artworkUrl100"), 600),
                genres=[g.get("name") for g in it.get("genres", []) if g.get("name")],
                slug=ascii_slug(str(it.get("name", ""))) or "pod",
            )
        )
    _map = _load_genre_name_map(country)
    for it in items:
        it.genres = _canonicalize_genres(it.genres or [], country, _map)
    return items[: _safe_limit(limit)]


def _itunes_search_by_genre(
    country: str, genre_id: str | int, limit: int = 50
) -> list[PodcastChartItem]:
    params = urllib.parse.urlencode(
        {
            "country": country,
            "media": "podcast",
            "entity": "podcast",
            "genreId": str(genre_id),
            "limit": _safe_limit(limit, 200),
        }
    )
    url = f"{ITUNES_SEARCH_URL}?{params}"
    if os.getenv("ECHOPRESS_VERBOSE"):
        print(f"[charts] search genre {country}:{genre_id}: {url}")
    data = _http_get_json(url)
    out: list[PodcastChartItem] = []
    for idx, it in enumerate(data.get("results", [])[: _safe_limit(limit)], start=1):
        cid = it.get("collectionId") or it.get("artistId") or it.get("trackId")
        if not cid:
            continue
        name = it.get("collectionName") or it.get("trackName") or it.get("artistName")
        if not name:
            continue
        art100 = it.get("artworkUrl100")
        art600 = it.get("artworkUrl600") or _upscale_artwork(art100, 600)
        out.append(
            PodcastChartItem(
                rank=idx,
                id=str(cid),
                name=str(name),
                artistName=str(it.get("artistName") or ""),
                url=str(it.get("collectionViewUrl") or it.get("trackViewUrl") or ""),
                artworkUrl100=art100,
                artworkUrl=art600,
                genres=None,
                slug=ascii_slug(str(name)) or "pod",
            )
        )
    return out


def _itunes_rss_top_by_genre(
    country: str, genre_id: str | int, limit: int = 50
) -> list[PodcastChartItem]:
    url = ITUNES_RSS_TOP_GENRE_URL.format(
        country=country, limit=_safe_limit(limit, 200), genre=str(genre_id)
    )
    if os.getenv("ECHOPRESS_VERBOSE"):
        print(f"[charts] legacy RSS genre {country}:{genre_id}: {url}")
    try:
        data = _http_get_json(url)
    except Exception:
        return []
    feed = data.get("feed") or {}
    entries = feed.get("entry") or []
    out: list[PodcastChartItem] = []
    for idx, it in enumerate(entries[: _safe_limit(limit)], start=1):
        # Best-effort parsing; RSS format uses 'im:' keys
        try:
            cid = (it.get("id", {}).get("attributes", {}) or {}).get("im:id") or it.get(
                "id", {}
            ).get("attributes", {}).get("im:id")
            name = (it.get("im:name", {}) or {}).get("label") or it.get("title", {}).get("label")
            artist = (it.get("im:artist", {}) or {}).get("label") or ""
            urlp = (it.get("id", {}) or {}).get("label") or ""
            images = it.get("im:image", []) or []
            art100 = None
            art600 = None
            for img in images:
                lab = img.get("label")
                if isinstance(lab, str):
                    if "100x100" in lab and not art100:
                        art100 = lab
                    # upscale later to 600
                    if not art600:
                        art600 = _upscale_artwork(lab, 600)
            if cid and name:
                out.append(
                    PodcastChartItem(
                        rank=idx,
                        id=str(cid),
                        name=str(name),
                        artistName=str(artist),
                        url=str(urlp),
                        artworkUrl100=art100,
                        artworkUrl=art600,
                        genres=None,
                        slug=ascii_slug(str(name)) or "pod",
                    )
                )
        except Exception:
            continue
    return out


def enrich_with_feed_urls(items: list[PodcastChartItem]) -> None:
    # The iTunes lookup API accepts comma-separated IDs and returns feedUrl.
    if not items:
        return
    ids = ",".join([i.id for i in items if i.id])
    params = urllib.parse.urlencode({"id": ids, "entity": "podcast"})
    url = f"{ITUNES_LOOKUP_URL}?{params}"
    try:
        data = _http_get_json(url)
    except urllib.error.URLError:
        return
    results = {str(r.get("collectionId")): r for r in data.get("results", [])}
    for it in items:
        meta = results.get(it.id)
        if meta:
            it.feedUrl = meta.get("feedUrl")


def write_charts_data(country: str, items: list[PodcastChartItem]) -> Path:
    settings = load_settings()
    out = settings.site_dir / "data" / "charts"
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "country": country,
        "updated_at": now_iso(),
        "podcasts": [i.to_dict() for i in items],
    }
    path = out / f"{country}.json"
    # Transitional compatibility write for Hugo/current-export. New discovery state
    # is also projected into data/archive/canonical/sites and data/indexes.
    dump_json(path, payload)
    record_chart_payload(country, payload, chart="top")
    return path


def write_genre_charts_data(
    country: str, items: list[PodcastChartItem], per_genre_limit: int = 10
) -> list[Path]:
    """Write per-genre charts based on the provided items.

    Files are written under data/charts/genres/{country}/{genre-slug}.json with shape:
    {
      "country": "se",
      "genre": "Komedi",
      "genre_slug": "komedi",
      "updated_at": "...",
      "podcasts": [ ... ]
    }
    """
    settings = load_settings()
    out_root = settings.site_dir / "data" / "charts" / "genres" / country
    out_root.mkdir(parents=True, exist_ok=True)

    # Collect genres preserving natural order by rank
    by_genre: dict[str, list[PodcastChartItem]] = {}
    for it in items:
        for g in it.genres or []:
            by_genre.setdefault(g, []).append(it)

    written: list[Path] = []
    for genre, plist in by_genre.items():
        # Already in rank order as input list is rank-sorted
        top = plist[:per_genre_limit]
        payload = {
            "country": country,
            "genre": genre,
            "genre_slug": ascii_slug(genre),
            "updated_at": now_iso(),
            "podcasts": [p.to_dict() for p in top],
        }
        path = out_root / f"{ascii_slug(genre)}.json"
        # Transitional compatibility write for Hugo/current-export. New discovery
        # state is also projected into site/global indexes.
        dump_json(path, payload)
        record_chart_payload(country, payload, chart="genre", genre=genre)
        written.append(path)
    return written


def _dedupe_ids(values: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = str(value).strip()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _read_json_object(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return raw if isinstance(raw, dict) else None


def _stable_chart_payload(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): _stable_chart_payload(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
            if k not in {"updated_at"}
        }
    if isinstance(value, list):
        return [_stable_chart_payload(item) for item in value]
    return value


def _payload_changed(existing: dict[str, Any] | None, payload: dict[str, Any]) -> bool:
    if existing is None:
        return True
    return _stable_chart_payload(existing) != _stable_chart_payload(payload)


def _existing_chart_payload(country: str, *, genre: str | None = None) -> dict[str, Any] | None:
    settings = load_settings()
    root = Path.cwd()
    if genre:
        slug = ascii_slug(genre)
        candidates = [
            settings.site_dir / "data" / "charts" / "genres" / country / f"{slug}.json",
            root / "data" / "archive" / "canonical" / country / "genres" / f"{slug}.json",
        ]
    else:
        candidates = [
            settings.site_dir / "data" / "charts" / f"{country}.json",
            root / "data" / "archive" / "canonical" / country / "charts.json",
        ]
    for path in candidates:
        payload = _read_json_object(path)
        if payload is not None:
            return payload
    return None


def _existing_category_payload(country: str, category: TaxonomyCategory) -> dict[str, Any] | None:
    root = Path.cwd()
    if category.is_subgenre:
        canonical_path = (
            root
            / "data"
            / "archive"
            / "canonical"
            / country
            / "subgenres"
            / str(category.parent_slug or "")
            / f"{category.slug}.json"
        )
    else:
        canonical_path = (
            root / "data" / "archive" / "canonical" / country / "genres" / f"{category.slug}.json"
        )
    for path in [category_chart_path(country, category), canonical_path]:
        payload = _read_json_object(path)
        if payload is not None:
            return payload
    return None


def _merge_chart_payload(
    existing: dict[str, Any] | None, incoming: dict[str, Any]
) -> dict[str, Any]:
    if not existing:
        return incoming
    payload = dict(existing)
    payload.update({k: v for k, v in incoming.items() if k != "podcasts"})
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(row: Any) -> None:
        if not isinstance(row, dict):
            return
        pid = str(row.get("id") or "").strip()
        if not pid or pid in seen:
            return
        seen.add(pid)
        rows.append(dict(row))

    for row in incoming.get("podcasts", []) or []:
        add(row)
    for row in existing.get("podcasts", []) or []:
        add(row)
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
    payload["podcasts"] = rows
    payload["updated_at"] = incoming.get("updated_at") or now_iso()
    return payload


def _top_chart_payload(country: str, items: list[PodcastChartItem]) -> dict[str, Any]:
    return {
        "country": country,
        "updated_at": now_iso(),
        "podcasts": [i.to_dict() for i in items],
    }


def _genre_chart_payload(country: str, genre: str, items: list[PodcastChartItem]) -> dict[str, Any]:
    return {
        "country": country,
        "genre": genre,
        "genre_slug": ascii_slug(genre),
        "updated_at": now_iso(),
        "podcasts": [p.to_dict() for p in items],
    }


def _write_top_chart_payload(country: str, payload: dict[str, Any]) -> Path:
    settings = load_settings()
    out = settings.site_dir / "data" / "charts"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{country}.json"
    dump_json(path, payload)
    record_chart_payload(country, payload, chart="top")
    return path


def _write_top_chart_payload_if_changed(country: str, payload: dict[str, Any]) -> tuple[Path, bool]:
    settings = load_settings()
    out = settings.site_dir / "data" / "charts"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{country}.json"
    if not _payload_changed(_read_json_object(path), payload):
        return path, False
    dump_json(path, payload)
    record_chart_payload(country, payload, chart="top")
    return path, True


def _write_genre_chart_payload(country: str, genre: str, payload: dict[str, Any]) -> Path:
    settings = load_settings()
    out_root = settings.site_dir / "data" / "charts" / "genres" / country
    out_root.mkdir(parents=True, exist_ok=True)
    path = out_root / f"{ascii_slug(genre)}.json"
    dump_json(path, payload)
    record_chart_payload(country, payload, chart="genre", genre=genre)
    return path


def _write_genre_chart_payload_if_changed(
    country: str, genre: str, payload: dict[str, Any]
) -> tuple[Path, bool]:
    settings = load_settings()
    out_root = settings.site_dir / "data" / "charts" / "genres" / country
    out_root.mkdir(parents=True, exist_ok=True)
    path = out_root / f"{ascii_slug(genre)}.json"
    if not _payload_changed(_read_json_object(path), payload):
        return path, False
    dump_json(path, payload)
    record_chart_payload(country, payload, chart="genre", genre=genre)
    return path, True


def _write_category_payload_if_changed(
    country: str, category: TaxonomyCategory, payload: dict[str, Any]
) -> tuple[Path, bool]:
    path = category_chart_path(country, category)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not _payload_changed(_read_json_object(path), payload):
        return path, False
    dump_json(path, payload)
    record_chart_payload(
        country,
        payload,
        chart="subgenre" if category.is_subgenre else "genre",
        genre=category.path,
    )
    return path, True


def _write_derived_genre_charts_if_changed(
    country: str, items: list[PodcastChartItem], per_genre_limit: int
) -> tuple[list[Path], list[str]]:
    by_genre: dict[str, list[PodcastChartItem]] = {}
    for item in items:
        for genre in item.genres or []:
            by_genre.setdefault(genre, []).append(item)

    written: list[Path] = []
    changed_genres: list[str] = []
    for genre, plist in by_genre.items():
        payload = _genre_chart_payload(country, genre, plist[:per_genre_limit])
        path, changed = _write_genre_chart_payload_if_changed(country, genre, payload)
        if changed:
            written.append(path)
            changed_genres.append(genre)
    return written, changed_genres


def _write_chart_update_state(country: str, result: ChartUpdateResult) -> Path:
    path = Path.cwd() / "data" / "state" / "runs" / "sites" / country / "chart_update.json"
    dump_json(
        path,
        {
            "site_key": country,
            "changed": result.changed,
            "scoped": result.scoped,
            "changed_genres": result.changed_genres,
            "touched_genres": result.touched_genres,
            "changed_category_paths": result.changed_category_paths
            or [ascii_slug(g) for g in result.changed_genres if ascii_slug(g)],
            "touched_category_paths": result.touched_category_paths
            or [ascii_slug(g) for g in result.touched_genres if ascii_slug(g)],
            "touched_podcast_ids": result.touched_podcast_ids,
            "chart_path": str(result.path),
            "updated_at": now_iso(),
        },
    )
    return path


def _genre_id_for_name(genre_map: dict[str, str], genre: str) -> str:
    if genre in genre_map:
        return genre_map[genre]
    wanted = ascii_slug(genre)
    for name, genre_id in genre_map.items():
        if ascii_slug(name) == wanted:
            return genre_id
    return ""


def _add_genre_candidate(
    value: str | None,
    *,
    by_name: dict[str, str],
    by_slug: dict[str, str],
) -> None:
    if not value:
        return
    name = str(value).strip()
    if not name:
        return
    by_name.setdefault(name.casefold(), name)
    slug = ascii_slug(name)
    if slug:
        by_slug.setdefault(slug, name)


def _resolve_genre_filters(country: str, genres: list[str]) -> list[str]:
    by_name: dict[str, str] = {}
    by_slug: dict[str, str] = {}
    for name in _load_genre_id_map(country):
        _add_genre_candidate(name, by_name=by_name, by_slug=by_slug)
    locale = get_locale(country)
    for name in locale.default_genres:
        _add_genre_candidate(name, by_name=by_name, by_slug=by_slug)
    for name in _locale_slug_map(country):
        _add_genre_candidate(name, by_name=by_name, by_slug=by_slug)

    settings = load_settings()
    roots = [
        settings.site_dir / "data" / "charts" / "genres" / country,
        Path.cwd() / "data" / "archive" / "canonical" / country / "genres",
    ]
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.glob("*.json")):
            payload = _read_json_object(path)
            name = str((payload or {}).get("genre") or path.stem)
            _add_genre_candidate(name, by_name=by_name, by_slug=by_slug)

    selected: list[str] = []
    seen: set[str] = set()
    for item in genres:
        raw = str(item).strip()
        if not raw:
            continue
        name = by_name.get(raw.casefold()) or by_slug.get(ascii_slug(raw)) or raw
        slug = ascii_slug(name)
        if slug and slug not in seen:
            seen.add(slug)
            selected.append(name)
    return selected


def _fetch_genre_chart_items(
    *,
    country: str,
    genre: str,
    genre_id: str,
    genre_limit: int,
    slug_map: dict[str, str],
    with_lookup: bool,
) -> list[PodcastChartItem]:
    gitems: list[PodcastChartItem] = []
    try:
        slug = slug_map.get(genre) or ascii_slug(genre)
        gitems = fetch_top_podcasts_by_genre_slug(country=country, slug=slug, limit=genre_limit)
    except Exception:
        gitems = []
    if genre_id and len(gitems) < max(10, min(50, _safe_limit(genre_limit))):
        try:
            rss_items = _itunes_rss_top_by_genre(
                country=country, genre_id=genre_id, limit=genre_limit
            )
            if rss_items:
                if not gitems:
                    gitems = rss_items
                else:
                    seen = {i.id for i in gitems}
                    for item in rss_items:
                        if item.id not in seen:
                            gitems.append(item)
                            seen.add(item.id)
                if os.getenv("ECHOPRESS_VERBOSE"):
                    print(
                        f"[charts] genre {genre} ({genre_id}): "
                        f"backfilled via legacy RSS (+{len(rss_items)})"
                    )
        except Exception:
            pass
    if genre_id and len(gitems) < _safe_limit(genre_limit):
        try:
            extra = _itunes_search_by_genre(country=country, genre_id=genre_id, limit=genre_limit)
            if extra:
                seen2 = {i.id for i in gitems}
                added = 0
                for item in extra:
                    if item.id not in seen2:
                        gitems.append(item)
                        seen2.add(item.id)
                        added += 1
                if os.getenv("ECHOPRESS_VERBOSE") and added:
                    print(
                        f"[charts] genre {genre} ({genre_id}): " f"backfilled via Search (+{added})"
                    )
        except Exception:
            pass
    if with_lookup and gitems:
        time.sleep(0.2)
        enrich_with_feed_urls(gitems)
    if os.getenv("ECHOPRESS_VERBOSE"):
        print(f"[charts] genre {genre} ({genre_id or 'slug'}): {len(gitems)} items")
    return gitems[: _safe_limit(genre_limit)]


def _load_genre_id_map(country: str) -> dict[str, str]:
    """Load genre name -> Apple genre ID mapping from site data if present.

    Looks for JSON at:
      - data/genre_ids/{country}.json
      - data/genre_ids.json

    Expected format is either an object mapping names to IDs:
      { "Komedi": "1303", "Historia": "1487" }

    or a list of objects with keys name and id.
    """
    settings = load_settings()
    base = settings.site_dir / "data"
    candidates = [base / "genre_ids" / f"{country}.json", base / "genre_ids.json"]
    for p in candidates:
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(raw, dict):
                return {str(k): str(v) for k, v in raw.items()}
            if isinstance(raw, list):
                out: dict[str, str] = {}
                for it in raw:
                    if isinstance(it, dict) and it.get("name") and it.get("id"):
                        out[str(it["name"])] = str(it["id"])  # type: ignore[index]
                if out:
                    return out
    return {}


def _locale_slug_map(country: str) -> dict[str, str]:
    locale = get_locale(country)
    return locale.apple_genre_slugs


def _load_genre_name_map(country: str) -> dict[str, str]:
    """Load optional site-provided name mappings; fall back to built-ins.

    Looks for JSON at:
      - data/genre_map/{country}.json
      - data/genre_map.json

    Format: {"Comedy": "Komedi", ...}
    """
    settings = load_settings()
    base = settings.site_dir / "data"
    candidates = [base / "genre_map" / f"{country}.json", base / "genre_map.json"]
    out: dict[str, str] = {}
    for p in candidates:
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    out.update({str(k): str(v) for k, v in raw.items()})
            except Exception:
                continue
    locale = get_locale(country)
    for key, value in locale.genre_name_map.items():
        out[key] = value
    return out


def _canonicalize_genres(
    genres: list[str], country: str, name_map: dict[str, str] | None = None
) -> list[str]:
    """Map raw Apple genre labels into our canonical Swedish set.

    - Preserves already-Swedish labels from the site list.
    - Maps known English labels via provided mapping or built-ins.
    - Deduplicates and returns a stable, sorted list.
    """
    if not genres:
        return []
    # Allow injection for tests or single-pass callers
    name_map = name_map or _load_genre_name_map(country)
    locale = get_locale(country)
    canonical = set(locale.default_genres)
    # Keep locale labels as-is, map others
    mapped: set[str] = set()
    for g in genres:
        g = str(g).strip()
        if not g:
            continue
        if g in canonical:
            mapped.add(g)
            continue
        mapped.add(name_map.get(g, g))
    # Ensure deterministic order
    return sorted(mapped)


def update_charts(
    country: str = "se",
    limit: int = 10,
    with_lookup: bool = True,
    genre_limit: int = 10,
    genres: list[str] | None = None,
    subgenres: list[str] | None = None,
    include_subgenres: bool = False,
    merge_existing: bool = False,
) -> ChartUpdateResult:
    result = _update_charts_impl(
        country=country,
        limit=limit,
        with_lookup=with_lookup,
        genre_limit=genre_limit,
        genres=genres,
        subgenres=subgenres,
        include_subgenres=include_subgenres,
        merge_existing=merge_existing,
    )
    _write_chart_update_state(country, result)
    return result


def _update_charts_impl(
    country: str = "se",
    limit: int = 10,
    with_lookup: bool = True,
    genre_limit: int = 10,
    genres: list[str] | None = None,
    subgenres: list[str] | None = None,
    include_subgenres: bool = False,
    merge_existing: bool = False,
) -> ChartUpdateResult:
    slug_map = _locale_slug_map(country)
    settings = load_settings()
    path = settings.site_dir / "data" / "charts" / f"{country}.json"
    touched_ids: list[str] = []
    touched_genres: list[str] = []
    touched_category_paths: list[str] = []
    changed = False
    changed_genres: list[str] = []
    changed_category_paths: list[str] = []
    genre_map = _load_genre_id_map(country)
    selected_genres = (
        resolve_taxonomy_filters(country, genres, include_subgenres=False, level=1)
        if genres
        else []
    )
    selected_subgenres = (
        resolve_taxonomy_filters(country, subgenres, include_subgenres=True, level=2)
        if subgenres
        else []
    )
    selected_categories = selected_genres + selected_subgenres
    scoped = bool(genres or subgenres or merge_existing)

    if selected_categories:
        for category in selected_categories:
            gname = category.name
            gid = category.id or _genre_id_for_name(genre_map, gname)
            gitems = _fetch_genre_chart_items(
                country=country,
                genre=gname,
                genre_id=gid,
                genre_limit=genre_limit,
                slug_map=slug_map,
                with_lookup=with_lookup,
            )
            touched_ids.extend(i.id for i in gitems if i.id)
            incoming = category_payload(country, category, [i.to_dict() for i in gitems])
            if category.is_subgenre:
                incoming["minimum_podcasts_for_indexing"] = MIN_SUBGENRE_PODCASTS
                incoming["seo_indexable"] = len(gitems) >= MIN_SUBGENRE_PODCASTS
            payload = (
                _merge_chart_payload(_existing_category_payload(country, category), incoming)
                if merge_existing
                else incoming
            )
            _, genre_changed = _write_category_payload_if_changed(country, category, payload)
            if genre_changed:
                changed = True
                changed_genres.append(gname)
                changed_category_paths.append(category.path)
            touched_genres.append(gname)
            touched_category_paths.append(category.path)
        if not path.exists():
            existing_top = _existing_chart_payload(country)
            path, top_changed = _write_top_chart_payload_if_changed(
                country,
                (
                    existing_top
                    if existing_top is not None
                    else {"country": country, "updated_at": now_iso(), "podcasts": []}
                ),
            )
            changed = changed or top_changed
        return ChartUpdateResult(
            path=path,
            touched_podcast_ids=_dedupe_ids(touched_ids),
            touched_genres=touched_genres,
            changed=changed,
            changed_genres=changed_genres,
            scoped=scoped,
            touched_category_paths=_dedupe_ids(touched_category_paths),
            changed_category_paths=_dedupe_ids(changed_category_paths),
        )

    items = fetch_top_podcasts(country=country, limit=limit)
    touched_ids.extend(i.id for i in items if i.id)
    if os.getenv("ECHOPRESS_VERBOSE"):
        print(f"[charts] overall fetched: {len(items)}")
    if with_lookup:
        # Be gentle; Apple's APIs are rate-limited.
        time.sleep(0.2)
        enrich_with_feed_urls(items)
    if merge_existing:
        payload = _merge_chart_payload(
            _existing_chart_payload(country), _top_chart_payload(country, items)
        )
        path, top_changed = _write_top_chart_payload_if_changed(country, payload)
    else:
        path, top_changed = _write_top_chart_payload_if_changed(
            country, _top_chart_payload(country, items)
        )
    changed = changed or top_changed
    # First write derived per-genre breakdowns from the overall list
    if not merge_existing:
        _, derived_changed_genres = _write_derived_genre_charts_if_changed(
            country, items, per_genre_limit=genre_limit
        )
        changed_genres.extend(derived_changed_genres)
        changed = changed or bool(derived_changed_genres)

    # If a genre ID map exists, fetch real per-genre charts and overwrite
    if os.getenv("ECHOPRESS_VERBOSE"):
        print(f"[charts] per-genre map entries: {len(genre_map)}")
    if genre_map and not merge_existing:
        for gname, gid in genre_map.items():
            if not gid:
                continue
            gitems = _fetch_genre_chart_items(
                country=country,
                genre=gname,
                genre_id=gid,
                genre_limit=genre_limit,
                slug_map=slug_map,
                with_lookup=with_lookup,
            )
            touched_ids.extend(i.id for i in gitems if i.id)
            _, genre_changed = _write_genre_chart_payload_if_changed(
                country, gname, _genre_chart_payload(country, gname, gitems)
            )
            if genre_changed:
                changed = True
                changed_genres.append(gname)
            touched_genres.append(gname)
            touched_category_paths.append(ascii_slug(gname))
    if include_subgenres and not merge_existing:
        for category in load_taxonomy_categories(country, include_subgenres=True):
            if not category.is_subgenre or not category.id:
                continue
            gitems = _fetch_genre_chart_items(
                country=country,
                genre=category.name,
                genre_id=category.id,
                genre_limit=genre_limit,
                slug_map=slug_map,
                with_lookup=with_lookup,
            )
            touched_ids.extend(i.id for i in gitems if i.id)
            payload = category_payload(country, category, [i.to_dict() for i in gitems])
            payload["minimum_podcasts_for_indexing"] = MIN_SUBGENRE_PODCASTS
            payload["seo_indexable"] = len(gitems) >= MIN_SUBGENRE_PODCASTS
            _, category_changed = _write_category_payload_if_changed(country, category, payload)
            if category_changed:
                changed = True
                changed_genres.append(category.name)
                changed_category_paths.append(category.path)
            touched_genres.append(category.name)
            touched_category_paths.append(category.path)
    return ChartUpdateResult(
        path=path,
        touched_podcast_ids=_dedupe_ids(touched_ids),
        touched_genres=touched_genres,
        changed=changed,
        changed_genres=_dedupe_ids(changed_genres),
        scoped=scoped,
        touched_category_paths=_dedupe_ids(touched_category_paths),
        changed_category_paths=_dedupe_ids(changed_category_paths),
    )
