from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def copy_path(src: Path, dst: Path) -> None:
    if not src.exists():
        return
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def main() -> None:
    parser = argparse.ArgumentParser("prepare_hugo_preview")
    parser.add_argument("--site-dir", default="site")
    parser.add_argument("--out", default="/tmp/echopress-hugo-preview")
    parser.add_argument("--site", default="se")
    args = parser.parse_args()

    site_dir = Path(args.site_dir).resolve()
    out = Path(args.out).resolve()
    if out == site_dir or site_dir in out.parents or out in site_dir.parents:
        raise SystemExit("Use a separate directory for the Hugo preview")
    marker = out / ".echopress-preview"
    if out.exists() and any(out.iterdir()) and not marker.is_file():
        raise SystemExit("Preview output contains unrelated files. Choose an empty directory.")
    if marker.is_file():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    marker.touch()

    for rel in [
        "hugo.toml",
        "config/preview.toml",
        "i18n",
        "layouts",
        "themes",
        "content/genres",
        "content/pages",
        "content/pod",
        "data/authors.yaml",
        "data/charts",
        "data/genre_ids",
        "data/genre_map",
        "data/seo",
        "data/taxonomy",
        "static/css",
        "static/js",
        "static/klaro",
        "static/favicon.ico",
        "static/favicon.svg",
        "static/logo.svg",
        "static/logo-black.svg",
        "static/robots.txt",
    ]:
        copy_path(site_dir / rel, out / rel)

    print(f"[hugo-preview] source={out} site={args.site}")


if __name__ == "__main__":
    main()
