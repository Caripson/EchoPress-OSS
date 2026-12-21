from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path
from typing import Any

from .config import load_settings
from .locale import get_locale
from .utils import ascii_slug, plain_text, safe_write, slugify


class EpisodeMarkdownResult(list[Path]):
    """Tracks which episode markdown files were actually written."""

    def __init__(self) -> None:
        super().__init__()
        self.total: int = 0
        self.skipped: int = 0

    @property
    def written(self) -> int:
        return len(self)


def _episode_front_matter(
    podcast: dict[str, Any], ep: dict[str, Any], country: str, slug: str
) -> str:
    import yaml  # type: ignore

    fm = {
        "title": str(ep.get("title", "Untitled")),
        "slug": slug,
        "date": str(ep.get("pub_date")),
        "type": "podcast",
        "podcast": podcast.get("name"),
        "author": podcast.get("artistName"),
        "audio_url": ep.get("audio_url"),
        "duration": ep.get("duration"),
        "tags": ["podcast"],
        "country": country,
        "link": ep.get("link"),
        "image": podcast.get("artworkUrl") or podcast.get("artworkUrl100"),
    }
    return "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True) + "---\n"


def _state_key(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return path.name


def _load_state(path: Path) -> dict[str, dict[str, int]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        files = data.get("files", {})
        out: dict[str, dict[str, int]] = {}
        for key, meta in files.items():
            if not isinstance(meta, dict):
                continue
            try:
                out[str(key)] = {
                    "mtime": int(meta.get("mtime", 0)),
                    "size": int(meta.get("size", 0)),
                    "episodes": int(meta.get("episodes", 0)),
                }
            except Exception:
                continue
        return out
    except Exception:
        return {}


def _save_state(path: Path, state: dict[str, dict[str, int]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"files": state}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _api_episode_fallback(
    settings: Any, data: dict[str, Any], country: str
) -> list[dict[str, Any]]:
    podcast = data.get("podcast", {}) or {}
    site_slug = str(
        data.get("site_slug")
        or podcast.get("site_slug")
        or f"{podcast.get('slug') or ascii_slug(str(podcast.get('name', 'podcast')))}-{podcast.get('id')}"
    ).strip()
    if not site_slug:
        return []
    path = settings.site_dir / "static" / "api" / country / "podcasts" / site_slug / "episodes.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    episodes = payload.get("episodes")
    if not isinstance(episodes, list):
        return []
    out: list[dict[str, Any]] = []
    for ep in episodes:
        if not isinstance(ep, dict):
            continue
        ep_id = str(ep.get("id") or ep.get("slug") or "").strip()
        out.append(
            {
                "title": ep.get("title"),
                "description": ep.get("description"),
                "duration": ep.get("duration"),
                "audio_url": ep.get("audio_url"),
                "guid": ep.get("guid"),
                "link": ep.get("page_url"),
                "pub_date": ep.get("published_at") or ep.get("pub_date"),
                "slug": ep_id or ascii_slug(str(ep.get("title", ""))),
            }
        )
    return out


def generate_episodes_markdown(
    country: str = "se", per_podcast: int | None = None
) -> EpisodeMarkdownResult:
    result = EpisodeMarkdownResult()
    if per_podcast is not None and per_podcast <= 0:
        return result
    settings = load_settings()
    data_dir = settings.site_dir / "data" / "episodes"
    # Episodes will be nested under /<pod_id>/<pod_slug>/episodes/<ep_slug>.md
    content_root = settings.site_dir / "content"
    cache_dir = settings.site_dir / ".cache" / "episodes-md"
    state_path = cache_dir / f"{country}.json"
    state = _load_state(state_path)
    new_state: dict[str, dict[str, int]] = {}
    cache_enabled = per_podcast in (None, 0)

    for jf in sorted(data_dir.glob("*.json")):
        stat = None
        try:
            stat = jf.stat()
        except FileNotFoundError:
            continue
        key = _state_key(jf, data_dir)
        if cache_enabled:
            prev = state.get(key)
            if (
                prev
                and prev.get("mtime") == getattr(stat, "st_mtime_ns", None)
                and prev.get("size") == stat.st_size
            ):
                episodes_prev = prev.get("episodes", 0)
                result.total += episodes_prev
                result.skipped += episodes_prev
                new_state[key] = prev
                continue

        data = json.loads(jf.read_text(encoding="utf-8"))
        if (data.get("country") or "se") != country:
            continue
        podcast = data.get("podcast", {})
        episodes = data.get("episodes", [])
        if not episodes:
            episodes = _api_episode_fallback(settings, data, country)
        if per_podcast is not None and per_podcast > 0:
            episodes = episodes[:per_podcast]
        pod_id = str(podcast.get("id", ""))
        pod_slug = podcast.get("slug") or ascii_slug(str(podcast.get("name", ""))) or "pod"
        locale = get_locale(country)
        headings = locale.headings
        for ep in episodes:
            # Prefer slug from data if present
            ep_slug = (
                ep.get("slug")
                or ascii_slug(str(ep.get("title", "")))
                or ascii_slug(str(ep.get("guid", "")))
            )
            # Ensure filename is not excessively long; append a short hash for uniqueness
            if ep_slug and len(ep_slug) > 100:
                gids = str(ep.get("guid", ""))
                suf = hashlib.md5(gids.encode("utf-8")).hexdigest()[:8] if gids else ""
                ep_slug = ep_slug[:100].rstrip("-") + (f"-{suf}" if suf else "")
            fm = _episode_front_matter(podcast, ep, country, ep_slug)
            # Try to include AI review if a matching processed JSON exists.
            review_body = ""
            _pname = str(podcast.get("name", ""))
            _guid = str(ep.get("guid", ""))
            _key = slugify(f"{_pname}-{_guid}")
            processed_json = settings.content_processed_dir / f"{_key}.json"
            if processed_json.exists():
                try:
                    data: dict[str, Any] = json.loads(processed_json.read_text(encoding="utf-8"))
                except Exception:
                    data = {}
                review = data.get("review", "")
                takeaways = data.get("takeaways", [])
                quotes = data.get("quotes", [])
                parts: list[str] = []
                if review:
                    parts.append(f"\n## {headings['ai_review']}\n")
                    parts.append(review.strip() + "\n\n")
                if takeaways:
                    parts.append(f"## {headings['key_takeaways']}\n")
                    for t in takeaways:
                        parts.append(f"- {t}\n")
                    parts.append("\n")
                if quotes:
                    parts.append(f"## {headings['quotes']}\n")
                    for q in quotes:
                        text = q.get("text") if isinstance(q, dict) else str(q)
                        ts = q.get("timestamp") if isinstance(q, dict) else None
                        speaker = q.get("speaker") if isinstance(q, dict) else None
                        meta = ""
                        if speaker:
                            meta += f"{speaker}"
                        if ts:
                            meta += f" @ {ts}"
                        meta = f" ({meta})" if meta else ""
                        parts.append(f"> {text}{meta}\n\n")
                review_body = "".join(parts)
            # Keep feed text out of the HTML, Markdown link and Hugo shortcode parsers.
            desc = html.escape(plain_text(ep.get("description")), quote=False)
            desc = desc.replace("{", "&#123;").replace("[", "&#91;")
            if desc:
                review_body = review_body + f"\n## {locale.description_heading}\n\n" + desc + "\n"
            body = review_body + "\n"
            out_dir = content_root / pod_id / pod_slug / "episodes"
            out_dir.mkdir(parents=True, exist_ok=True)
            # Language-specific suffix
            lang_suffix = locale.content_suffix
            path = out_dir / f"{ep_slug}{lang_suffix}"
            result.total += 1
            if safe_write(path, fm + body):
                result.append(path)
            else:
                result.skipped += 1
        new_state[key] = {
            "mtime": getattr(stat, "st_mtime_ns", 0),
            "size": stat.st_size,
            "episodes": len(episodes),
        }
    _save_state(state_path, new_state)
    return result
