"""Build the project and demo together, independently of local archives."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from echopress.demo import collect_shows, write_content
from echopress.locale import get_locale
from scripts.check_pages import check_pages

ROOT = Path(__file__).resolve().parents[1]


# Only these theme files can cross over from the full, potentially populated site.
MARKETS = ("se", "us", "dk", "no", "fi")
PODRIN_PARTIALS = (
    "podrin-header",
    "country-flag",
    "home-mosaic",
    "charts-mosaic",
    "episode-player",
    "full-player",
)
PODRIN_STATIC = ("logo.svg", "favicon.svg", "css/site.css", "js/site.js")


def _theme_file(site: Path, path: str) -> Path:
    src = site / path
    if src.resolve() != site.resolve() / path or not src.is_file():
        raise ValueError(f"Missing file or symlink in Podrin theme: {path}")
    return src


def _write_languages(site: Path, source: Path) -> None:
    """Expose just the titles and labels in the guide, never the site's configuration."""
    languages = tomllib.loads(_theme_file(site, "hugo.toml").read_text("utf-8"))["languages"]
    markets = []
    for key in MARKETS:
        labels = tomllib.loads(_theme_file(site, f"i18n/{key}.toml").read_text("utf-8"))
        markets.append(
            {
                "key": key,
                "name": languages[key]["languageName"],
                "locale": languages[key]["languageCode"],
                "headline": labels["mosaic_title"]["other"],
                "charts": labels["top_podcasts"]["other"],
                "categories": labels["categories"]["other"],
                "news": get_locale(key).genre_name_map["News"],
            }
        )
    output = source / "data" / "markets.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(markets, ensure_ascii=False), encoding="utf-8")


def _add_podrin_theme(site: Path, source: Path) -> None:
    files = {"i18n/se.toml": "i18n/sv.toml"}
    for name in PODRIN_PARTIALS:
        path = f"layouts/partials/{name}.html"
        files[path] = path
    for name in PODRIN_STATIC:
        files[f"static/{name}"] = f"static/demo/assets/{Path(name).name}"
    for origin, destination in files.items():
        src = _theme_file(site, origin)
        target = source / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)


def build_pages(base_url: str, shows: dict[str, dict], *, root: Path = ROOT) -> Path:
    """Replace build/pages only after validating a completely new artifact."""
    url = urlsplit(base_url)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Expected an absolute base URL without credentials, query or fragment")
    base_url = base_url.rstrip("/") + "/"
    target = root / "build" / "pages"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        source = Path(temp) / "source"
        output = Path(temp) / "public"
        shutil.copytree(
            root / "pages",
            source,
            ignore=shutil.ignore_patterns("public", "resources", ".hugo_build.lock", ".DS_Store"),
        )
        _add_podrin_theme(root / "site", source)
        _write_languages(root / "site", source)
        write_content(source, shows)
        subprocess.run(
            [
                os.environ.get("HUGO", "hugo"),
                "--source",
                str(source),
                "--destination",
                str(output),
                "--baseURL",
                base_url,
                "--minify",
                "--panicOnWarning",
            ],
            check=True,
        )
        check_pages(output, base_url, shows)
        if target.is_symlink():
            raise ValueError("Refusing to overwrite a symlink")
        if target.exists():
            target.rename(Path(temp) / "previous")
        output.rename(target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:1314/")
    args = parser.parse_args()
    shows = collect_shows(ROOT / "site")
    target = build_pages(args.base_url, shows)
    count = sum(len(show["params"]["episodes"]) for show in shows.values())
    print(f"Verified {len(shows)} podcasts and {count} episodes in {target}")


if __name__ == "__main__":
    main()
