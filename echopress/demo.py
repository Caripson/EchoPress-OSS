"""Small, self-contained Swedish chart for the public Hugo example."""

from __future__ import annotations

import json
import re
import textwrap
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree.ElementTree import ParseError

from . import charts, feeds
from .identity import normalize_feed_url
from .utils import ascii_slug, now_iso, plain_text

SHOW_LIMIT = 20
EPISODE_LIMIT = 3
MAX_BYTES = 16 * 1024 * 1024

# Never follow a feed supplied by a chart to an arbitrary host on a CI runner.
# Redirects go through the same check, including the SR API's public endpoint.
FEED_HOSTS = {
    "api.sr.se",
    "public-api.sr.se",
    "feed.pod.space",
    "feeds.acast.com",
    "rss.podplaystudio.com",
    "feeds.megaphone.fm",
    "feeds.simplecast.com",
    "rss.art19.com",
    "feed.podbean.com",
    "feeds.libsyn.com",
    "anchor.fm",
    "feeds.transistor.fm",
    "feeds.buzzsprout.com",
    "feeds.redcircle.com",
    "feeds.podimo.com",
    "feeds.captivate.fm",
    "feeds.spreaker.com",
}


def _text(value: str | None, width: int) -> str:
    value = plain_text(value)
    value = re.sub(r"(?i)(?:https?://|www\.)\S+|\S+@\S+", "", value)
    return textwrap.shorten(value, width=width, placeholder="…")


def _https(url: str | None) -> str:
    if not url or re.search(r"[\s\\\x00-\x1f]", url):
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.username is not None or parts.port not in (443, None):
            return ""
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", parts.hostname or ""):
            return ""
        if re.search(
            r"(?:^|&)(?:token|key|auth|api_key|signature|x-amz-[^=]*)=", parts.query, re.I
        ):
            return ""
    except ValueError:
        return ""
    return url


def _check_feed(url: str) -> None:
    if urlsplit(_https(url)).hostname not in FEED_HOSTS:
        raise ValueError("Unapproved feed host")


class _FeedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_feed(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url: str) -> bytes:
    _check_feed(url)
    request = urllib.request.Request(url, headers={"User-Agent": "EchoPress/1.0"})
    with urllib.request.build_opener(_FeedRedirect()).open(request, timeout=18) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or b"<!DOCTYPE" in raw.upper():
        raise ValueError("Unexpected RSS size or document type")
    return raw


def _average_minutes(episodes: list[dict]) -> int | None:
    seconds = []
    for episode in episodes:
        value = episode["duration"]
        if not re.fullmatch(r"[0-9]{1,6}(?::[0-5]?[0-9]){0,2}", value):
            continue
        total = 0
        for part in value.split(":"):
            total = total * 60 + int(part)
        if total:
            seconds.append(total)
    return max(1, round(sum(seconds) / (60 * len(seconds)))) if seconds else None


def _show(item: charts.PodcastChartItem, excluded: set[str]) -> dict | None:
    try:
        raw = _download(item.feedUrl or "")
        feed = feeds._parse_feed_xml(raw, limit=EPISODE_LIMIT, fallback_date="")
        episodes = []
        seen = set()
        for episode in feed["episodes"][:EPISODE_LIMIT]:
            audio = _https(episode["audio_url"])
            keys = {episode["guid"] or audio, audio}
            if not audio or keys & excluded or keys & seen:
                continue
            seen.update(keys)
            episodes.append(
                {
                    "title": _text(episode["title"], 180) or "Avsnitt",
                    "audio": audio,
                    "date": episode["pub_date"],
                    "duration": episode["duration"] or "",
                    "summary": _text(episode["description"], 260),
                }
            )
        if not episodes:
            return None
        name = _text(item.name, 110)
        if not name:
            return None
        artist = _text(item.artistName, 100)
        artwork = _https(item.artworkUrl)
        if not (urlsplit(artwork).hostname or "").endswith(".mzstatic.com"):
            artwork = ""
        summary = _text(feed["description"], 260)
        credit = f" med {artist}" if artist else ""
        return {
            "title": name,
            "weight": item.rank,
            "description": textwrap.shorten(
                f"Lyssna på {name}{credit}. {summary}", width=155, placeholder="…"
            ),
            "params": {
                "lang": "sv",
                "artist": artist,
                "art": artwork,
                "genre": _text((item.genres or ["Poddar"])[0], 55) or "Poddar",
                "average": _average_minutes(episodes),
                "intro": summary,
                "apple": f"https://podcasts.apple.com/se/podcast/id{item.id}",
                "episodes": episodes,
            },
        }
    except (OSError, HTTPException, ValueError, ParseError, LookupError):
        # Do not echo feed URLs, remote error messages or user content into CI logs.
        print(f"Skipped unavailable feed at chart position {item.rank}.")
        return None


def collect_shows(site: Path) -> dict[str, dict]:
    """Collect at most twenty distinct podcasts, never per-category lists."""
    items = charts.fetch_top_podcasts("se", SHOW_LIMIT)[:SHOW_LIMIT]
    charts.enrich_with_feed_urls(items)
    overrides = feeds._load_yaml_feed_overrides(site, "se")
    excluded, excluded_episodes = feeds._load_yaml_exclusions(site, "se")
    selection = {}
    seen_feeds = set()
    for item in items:
        if not re.fullmatch(r"[0-9]{1,14}", item.id) or item.id in excluded or not item.name:
            continue
        item.feedUrl = item.feedUrl or overrides.get(item.id, {}).get("feedUrl")
        url = normalize_feed_url(_https(item.feedUrl))
        if not url or url in seen_feeds:
            continue
        seen_feeds.add(url)
        excluded.add(item.id)
        slug = ascii_slug(item.name)[:60].strip("-") or "podd"
        selection[f"{slug}-{item.id}"] = item

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = pool.map(lambda item: _show(item, excluded_episodes), selection.values())
        shows = {slug: show for slug, show in zip(selection, results) if show}
    if len(shows) < 10:
        raise RuntimeError("Too few playable shows. Keeping the last successful deployment.")
    return shows


def genre_paths(shows: dict[str, dict]) -> dict[str, str]:
    """Build distinct safe category paths from only the shows in this week's demo."""
    genres = sorted({show["params"]["genre"] for show in shows.values()})
    result = {}
    for genre in genres:
        stem = ascii_slug(genre)[:55].strip("-") or "poddar"
        slug = stem
        serial = 1
        while slug in result:
            serial += 1
            slug = f"{stem}-{serial}"
        result[slug] = genre
    return result


def write_content(source: Path, shows: dict[str, dict]) -> None:
    """Write only allowlisted front matter in an isolated Hugo project."""
    if not 1 <= len(shows) <= SHOW_LIMIT:
        raise ValueError("Expected 1–20 podcasts")
    for slug, data in shows.items():
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError("Unsafe podcast slug")
        if not 1 <= len(data["params"]["episodes"]) <= EPISODE_LIMIT:
            raise ValueError("Expected 1–3 episodes per podcast")
        path = source / "content" / "demo" / f"{slug}.md"
        path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    for slug, genre in genre_paths(shows).items():
        folder = source / "content" / "demo" / "genres" / slug
        folder.mkdir(parents=True, exist_ok=True)
        page = {
            "title": f"{genre} – Svenska poddar | Podrin",
            "description": f"Lyssna på svenska poddar inom {genre.lower()} och deras senaste avsnitt i Podrin.",
            "params": {"lang": "sv", "view": "genre", "genre": genre},
        }
        (folder / "_index.md").write_text(
            json.dumps(page, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    (source / "data").mkdir(exist_ok=True)
    (source / "data" / "chart.json").write_text(
        json.dumps({"updated": now_iso()}), encoding="utf-8"
    )
