"""Build the five Podrin sites from synthetic RSS without using a real catalog."""

from __future__ import annotations

import argparse
import math
import os
import re
import subprocess
import tempfile
import wave
from contextlib import chdir
from pathlib import Path

from echopress.api_export import export_api_for_podcasts
from echopress.archive import export_current, update_archive
from echopress.episodes_md import generate_episodes_markdown
from echopress.feeds import _parse_feed_xml, bootstrap_due_queue
from echopress.genres import generate_genre_pages
from echopress.locale import get_locale
from echopress.pod_pages import generate_podcast_pages
from echopress.utils import ascii_slug, dump_json, episode_data_path, slugify
from scripts.prepare_hugo_preview import copy_path

ROOT = Path(__file__).resolve().parents[1]
COUNTRIES = ("se", "us", "dk", "no", "fi")
MARKER = ".echopress-multisite-example"
# The sample must never pick up site/data/episodes, site/static/api or a real archive.
INPUTS = (
    "hugo.toml",
    "layouts",
    "content/pages",
    "i18n",
    "data/genre_ids",
    "data/genre_map",
    "data/seo",
    "data/taxonomy",
    "static/css",
    "static/js",
    "static/logo.svg",
    "static/logo-black.svg",
    "static/favicon.ico",
    "static/favicon.svg",
)


def _sample_audio() -> None:
    """A quiet four-note chime so the local player works without a media server."""
    rate = 16000
    with wave.open("site/static/example.wav", "wb") as stream:
        stream.setparams((1, 1, rate, 0, "NONE", "not compressed"))
        for hz in (330, 392, 494, 659):
            stream.writeframes(
                bytes(
                    128
                    + int(22 * math.sin(math.tau * hz * t / rate) * math.sin(math.pi * t / rate))
                    for t in range(rate)
                )
            )


def _sample_site(country: str, number: int) -> None:
    news = get_locale(country).genre_name_map["News"]
    charts = Path("site/data/charts")
    episodes = Path("site/data/episodes")
    pods = []
    # The shared show has the same ID and slug everywhere. The other is local.
    for rank, (pid, name) in enumerate(((101, "Radio Atlas"), (200 + number, news)), start=1):
        feed = f"https://example.org/{pid}.xml"
        art = "/radio-atlas.svg" if rank == 1 else "/local-news.svg"
        podcast = {
            "id": str(pid),
            "rank": rank,
            "name": name,
            "artistName": "EchoPress",
            "slug": ascii_slug(name),
            "feedUrl": feed,
            "artworkUrl": art,
            "artworkUrl100": art,
            "genres": [news],
        }
        xml = f"""<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
          <channel><title>{name}</title><description>{name} · EchoPress</description>
            <item><guid>sample-{pid}</guid><title>{name} · 01</title>
              <pubDate>Mon, 01 Jun 2026 10:00:00 GMT</pubDate>
              <itunes:duration>4</itunes:duration>
              <enclosure url="/example.wav" type="audio/wav" length="64044" />
            </item>
          </channel></rss>"""
        parsed = _parse_feed_xml(xml.encode("utf-8"))
        dump_json(
            episode_data_path(episodes, slugify(f"{name}-{pid}"), country),
            {**parsed, "country": country, "podcast": podcast, "feed": feed},
        )
        pods.append(podcast)
    chart = {"country": country, "podcasts": pods, "updated_at": "2026-06-01T10:00:00Z"}
    dump_json(charts / f"{country}.json", chart)
    dump_json(charts / "genres" / country / f"{ascii_slug(news)}.json", {**chart, "genre": news})
    update_archive(country=country, fetch=False)
    export_current(country)
    bootstrap_due_queue(country, if_needed=True)
    export_api_for_podcasts(country, seed=True)
    generate_episodes_markdown(country, per_podcast=1)
    generate_podcast_pages(country)
    generate_genre_pages(country)


def build_example(theme: str = "", *, root: Path = ROOT) -> Path:
    """Rebuild only a marked example directory, retaining it if generation fails."""
    target = root.resolve() / "build" / "multisite-example"
    if target.is_symlink() or (target.exists() and not (target / MARKER).is_file()):
        raise ValueError(f"Refusing to overwrite an unrelated directory at {target}")
    if theme and (
        not re.fullmatch(r"[a-zA-Z0-9_-]+", theme) or not (root / "site/themes" / theme).is_dir()
    ):
        raise ValueError(f"Unknown local theme {theme!r}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp) / "new"
        for path in INPUTS:
            copy_path(root / "site" / path, stage / "site" / path)
        for key in COUNTRIES:
            path = Path("data/sites") / f"{key}.json"
            copy_path(root / path, stage / path)
        copy_path(root / "examples/multisite", stage / "site/static")
        if theme:
            path = Path("site/themes") / theme
            copy_path(root / path, stage / path)
        with chdir(stage):
            _sample_audio()
            for number, country in enumerate(COUNTRIES, start=1):
                _sample_site(country, number)
            cmd = [os.getenv("HUGO", "hugo"), "-s", "site", "--minify", "--panicOnWarning"]
            if theme:
                cmd.extend(["--theme", theme])
            subprocess.run(cmd, check=True, env={**os.environ, "HUGO_FAST": "0", "HUGO_CI": "0"})
            Path(MARKER).touch()
        if target.exists():
            target.rename(Path(temp) / "previous")
        stage.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", default="")
    args = parser.parse_args()
    output = build_example(args.theme)
    print(f"Local archive in {output}/data, sites in {output}/site/public")
