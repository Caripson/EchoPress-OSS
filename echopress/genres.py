from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Iterable

from .config import load_settings
from .locale import get_locale
from .utils import ascii_slug, safe_write

MIN_SUBGENRE_PODCASTS = int(os.getenv("ECHOPRESS_MIN_SUBGENRE_PODCASTS", "15"))


def _add_candidate(value: str | None, by_name: dict[str, str], by_slug: dict[str, str]) -> None:
    if not value:
        return
    name = str(value).strip()
    if not name:
        return
    by_name.setdefault(name.casefold(), name)
    slug = ascii_slug(name)
    if slug:
        by_slug.setdefault(slug, name)


def _resolve_selected_genres(
    raw_genres: Iterable[str],
    all_genres: set[str],
    genre_dir: Path,
) -> list[str]:
    by_name: dict[str, str] = {}
    by_slug: dict[str, str] = {}
    for name in all_genres:
        _add_candidate(name, by_name, by_slug)
    if genre_dir.exists():
        for path in sorted(genre_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                payload = {}
            _add_candidate(str(payload.get("genre") or path.stem), by_name, by_slug)

    selected: list[str] = []
    seen: set[str] = set()
    for raw in raw_genres:
        value = str(raw).strip()
        if not value:
            continue
        name = by_name.get(value.casefold()) or by_slug.get(ascii_slug(value)) or value
        slug = ascii_slug(name)
        if slug and slug not in seen:
            seen.add(slug)
            selected.append(name)
    return selected


def _quote(value: object) -> str:
    return str(value).replace("'", "''")


def _subgenre_payloads(root: Path) -> list[tuple[str, dict]]:
    payloads: list[tuple[str, dict]] = []
    if not root.exists():
        return payloads
    for path in sorted(root.rglob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(payload, dict):
            continue
        payloads.append((path.relative_to(root).with_suffix("").as_posix(), payload))
    return payloads


def _subgenre_keys(rel: str, payload: dict) -> set[str]:
    genre_slug = str(payload.get("genre_slug") or "").strip("/")
    subgenre_slug = str(payload.get("subgenre_slug") or "").strip("/")
    category_path = str(payload.get("category_path") or "").strip("/")
    genre_name = ascii_slug(str(payload.get("genre") or ""))
    subgenre_name = ascii_slug(str(payload.get("subgenre") or ""))
    keys = {
        rel,
        category_path,
        "/".join(item for item in [genre_slug, subgenre_slug] if item),
        "/".join(item for item in [genre_name, subgenre_name] if item),
    }
    return {key for key in keys if key and "/" in key}


def _resolve_selected_subgenres(
    raw_subgenres: Iterable[str],
    payloads: list[tuple[str, dict]],
) -> list[tuple[str, dict]]:
    by_key: dict[str, tuple[str, dict]] = {}
    for rel, payload in payloads:
        for key in _subgenre_keys(rel, payload):
            by_key.setdefault(key.casefold(), (rel, payload))

    selected: list[tuple[str, dict]] = []
    seen: set[str] = set()
    for raw in raw_subgenres:
        value = str(raw).strip().strip("/")
        if not value:
            continue
        slug_path = "/".join(ascii_slug(part) for part in value.split("/") if ascii_slug(part))
        match = by_key.get(value.casefold()) or by_key.get(slug_path.casefold())
        if not match:
            continue
        rel, payload = match
        if rel not in seen:
            seen.add(rel)
            selected.append((rel, payload))
    return selected


def generate_genre_pages(
    country: str = "se",
    genres: list[str] | None = None,
    subgenres: list[str] | None = None,
) -> list[Path]:
    settings = load_settings()
    charts_path = settings.site_dir / "data" / "charts" / f"{country}.json"
    if not charts_path.exists():
        raise SystemExit(f"Charts data not found: {charts_path}")
    data = json.loads(charts_path.read_text(encoding="utf-8"))
    podcasts = data.get("podcasts", [])

    locale = get_locale(country)
    base = locale.default_genres
    all_genres: set[str] = set(base)
    for p in podcasts:
        for g in p.get("genres", []) or []:
            all_genres.add(str(g))

    out_root = settings.site_dir / "content" / "genres"
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    lang_suffix = locale.content_suffix

    # Root index for genres
    root_title = locale.genre_root_title
    # Include country so templates don't default to 'se' on root genres page
    safe_write(
        out_root / f"_index{lang_suffix}",
        f"---\ntitle: '{root_title}'\ncountry: {country}\n---\n",
    )

    genre_dir = settings.site_dir / "data" / "charts" / "genres" / country
    selected = (
        _resolve_selected_genres(genres, all_genres, genre_dir)
        if genres is not None
        else sorted(all_genres)
    )
    for g in selected:
        slug = ascii_slug(g)
        dirp = out_root / slug
        dirp.mkdir(parents=True, exist_ok=True)
        qg = _quote(g)
        fm = (
            "---\n"
            f"title: '{qg}'\n"
            f"country: {country}\n"
            "category_type: genre\n"
            f"genre_key: '{qg}'\n"
            f"genre_slug: '{slug}'\n"
            "robots: 'index,follow'\n"
            "---\n"
        )
        path = dirp / f"_index{lang_suffix}"
        safe_write(path, fm)
        written.append(path)

    subgenre_dir = settings.site_dir / "data" / "charts" / "subgenres" / country
    subgenre_payloads = _subgenre_payloads(subgenre_dir)
    selected_subgenres = (
        _resolve_selected_subgenres(subgenres, subgenre_payloads)
        if subgenres is not None
        else subgenre_payloads
    )
    for rel, payload in selected_subgenres:
        parts = [part for part in rel.split("/") if part]
        if len(parts) != 2:
            continue
        parent_slug, sub_slug = parts
        pods = payload.get("podcasts", []) or []
        min_count = int(payload.get("minimum_podcasts_for_indexing") or MIN_SUBGENRE_PODCASTS)
        indexable = bool(payload.get("seo_indexable", len(pods) >= min_count))
        title = str(payload.get("subgenre") or sub_slug)
        genre = str(payload.get("genre") or parent_slug)
        qtitle = _quote(title)
        qgenre = _quote(genre)
        category_path = str(payload.get("category_path") or rel).strip("/")
        robots = "index,follow" if indexable else "noindex,follow"
        dirp = out_root / parent_slug / sub_slug
        dirp.mkdir(parents=True, exist_ok=True)
        fm = (
            "---\n"
            f"title: '{qtitle}'\n"
            f"country: {country}\n"
            "category_type: subgenre\n"
            f"genre_key: '{qgenre}'\n"
            f"genre_slug: '{parent_slug}'\n"
            f"subgenre_key: '{qtitle}'\n"
            f"subgenre_slug: '{sub_slug}'\n"
            f"category_path: '{category_path}'\n"
            f"robots: '{robots}'\n"
            "---\n"
        )
        path = dirp / f"_index{lang_suffix}"
        safe_write(path, fm)
        written.append(path)

    return written
