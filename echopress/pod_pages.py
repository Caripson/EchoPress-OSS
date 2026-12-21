from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from .config import load_settings
from .identity import podcast_uid_for_feed_url
from .locale import get_locale
from .site_archive import site_slug_for_podcast
from .utils import safe_write


def _ascii_slug(value: str) -> str:
    s = value.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-+", "-", s)
    return s.strip("-")


def _yaml_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def generate_podcast_pages(
    country: str = "se", podcast_ids: list[str] | set[str] | None = None
) -> list[Path]:
    settings = load_settings()
    data_dir = settings.site_dir / "data" / "episodes"
    out_root = settings.site_dir / "content" / "pod"
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    # Language-specific suffix for multilingual Hugo output
    locale = get_locale(country)
    lang_suffix = locale.content_suffix
    allowed_ids = (
        {str(podcast_id).strip() for podcast_id in podcast_ids if str(podcast_id).strip()}
        if podcast_ids is not None
        else None
    )

    for jf in sorted(data_dir.glob("*.json")):
        data = json.loads(jf.read_text(encoding="utf-8"))
        if (data.get("country") or "se") != country:
            continue
        podcast = data.get("podcast", {})
        pod_id = str(podcast.get("id", ""))
        if allowed_ids is not None and pod_id not in allowed_ids:
            continue
        # Prefer explicit podcast name; fallback to feed title, then generic
        _nm = podcast.get("name")
        if not _nm or str(_nm).strip().lower() == "none":
            _nm = data.get("title") or "Podcast"
        name = str(_nm)
        # Determine a safe slug: prefer provided slug, else ASCII slug of name, else 'pod'.
        raw_slug = podcast.get("slug")
        if raw_slug is not None and str(raw_slug).strip():
            name_slug = _ascii_slug(str(raw_slug))
        else:
            name_slug = _ascii_slug(name)
        if not name_slug or name_slug == pod_id or name_slug == "-":
            name_slug = "pod"
        # Quote YAML scalars to avoid issues with ':' or special chars in titles.
        qname = name
        # Ensure episodes_key matches the episodes data filename key
        # (the data files are addressed by their stem under .Site.Data.episodes)
        episodes_key = jf.stem
        feed_url = str(data.get("feed") or podcast.get("feedUrl") or "").strip()
        podcast_uid = str(data.get("podcast_uid") or podcast.get("podcast_uid") or "").strip()
        if not podcast_uid and feed_url:
            podcast_uid = podcast_uid_for_feed_url(feed_url)
        site_slug = str(data.get("site_slug") or podcast.get("site_slug") or "").strip()
        if not site_slug:
            site_slug = str(site_slug_for_podcast(podcast) or "").strip()
        api_url = str(data.get("api_url") or "").strip() or (
            f"/api/{country}/podcasts/{site_slug}/episodes.json" if site_slug else ""
        )
        fm = (
            "---\n"
            f"title: {_yaml_quote(qname)}\n"
            f"type: pod\n"
            f"country: {country}\n"
            f"site_key: {country}\n"
            f"episodes_key: {_yaml_quote(episodes_key)}\n"
            f"site_slug: {_yaml_quote(site_slug)}\n"
            f"podcast_uid: {_yaml_quote(podcast_uid)}\n"
            f"api_url: {_yaml_quote(api_url)}\n"
            "---\n"
        )
        out_dir = out_root / pod_id / name_slug
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"_index{lang_suffix}"
        safe_write(path, fm)
        written.append(path)
    return written
