#!/usr/bin/env python3
"""
Simple link check: verify that episode links on pod pages exist in site/public.

- Scans site/public/pod/*/*/index.html
- Extracts hrefs on anchors with class="ep-title"
- For each href like /<id>/<slug>/episodes/<ep>/, checks that
  site/public/<id>/<slug>/episodes/<ep>/index.html exists.
Exits non-zero on failures; prints broken links.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PUBLIC = Path("site/public")


def find_pod_pages(root: Path) -> list[Path]:
    return list((root / "pod").glob("*/*/index.html"))


EP_HREF_RE = re.compile(
    r'<a[^>]*class="[^"]*ep-title[^"]*"[^>]*href=([\"\"])' r"(?P<href>[^\"\"]+)\1",
    re.I,
)


def extract_episode_hrefs(html: str) -> list[str]:
    return [m.group("href") for m in EP_HREF_RE.finditer(html)]


def target_exists(root: Path, href: str) -> bool:
    # only check absolute site-relative links
    if not href.startswith("/"):
        return True
    # normalize and ensure index.html exists
    p = root / href.lstrip("/")
    if p.is_dir():
        p = p / "index.html"
    return p.exists()


def main() -> int:
    if not PUBLIC.exists():
        print("site/public does not exist; build first.", file=sys.stderr)
        return 2
    broken: list[tuple[Path, str]] = []
    for page in find_pod_pages(PUBLIC):
        try:
            html = page.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        hrefs = extract_episode_hrefs(html)
        for href in hrefs:
            if not target_exists(PUBLIC, href):
                broken.append((page, href))

    if broken:
        print("Broken episode links:", file=sys.stderr)
        for page, href in broken:
            print(f"  {href}  (linked from {page})", file=sys.stderr)
        return 1
    print("OK: no broken episode links found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
