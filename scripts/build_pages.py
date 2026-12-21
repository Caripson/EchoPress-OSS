"""Build the project and demo together, independently of local archives."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from echopress.demo import collect_shows, write_content
from scripts.check_pages import check_pages

ROOT = Path(__file__).resolve().parents[1]


# Only these theme files can cross over from the full, potentially populated site.
PODRIN_PARTIALS = (
    "podrin-header",
    "country-flag",
    "home-mosaic",
    "charts-mosaic",
    "episode-player",
    "full-player",
)
PODRIN_STATIC = ("logo.svg", "favicon.svg", "css/site.css", "js/site.js")


def _add_podrin_theme(site: Path, source: Path) -> None:
    files = {"i18n/se.toml": "i18n/sv.toml"}
    for name in PODRIN_PARTIALS:
        path = f"layouts/partials/{name}.html"
        files[path] = path
    for name in PODRIN_STATIC:
        files[f"static/{name}"] = f"static/demo/assets/{Path(name).name}"
    for origin, destination in files.items():
        src = site / origin
        if src.resolve() != site.resolve() / origin or not src.is_file():
            raise ValueError(f"Missing file or symlink in Podrin theme: {origin}")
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
