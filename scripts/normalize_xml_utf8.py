#!/usr/bin/env python3
"""
Normalize XML files in site/cache/rss to UTF-8 for consistent downstream parsing.

Hugo's XML data loader does not support legacy encodings like windows-1252.
This script detects an XML declaration with a non-UTF-8 encoding, decodes the
file accordingly, updates the declaration to utf-8, and writes UTF-8 bytes.

Safe to run repeatedly; files already in UTF-8 are left untouched.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RSS_DIR = ROOT / "site" / "cache" / "rss"


def detect_declared_encoding(b: bytes) -> str | None:
    # Look for encoding in the XML declaration within the first 1KB
    m = re.search(rb"<\?xml[^>]*encoding=([\'\"])\s*([^\'\"]+)\s*\1", b[:1024], re.I)
    if not m:
        return None
    try:
        return m.group(2).decode("ascii", "ignore").strip().lower()
    except Exception:
        return None


def rewrite_decl_to_utf8(text: str) -> str:
    # Replace the declared encoding value with utf-8 (case-insensitive)
    return re.sub(
        r"(<\?xml[^>]*encoding=)([\'\"])\s*[^\'\"]+\s*(\2)",
        r"\1\2utf-8\3",
        text,
        count=1,
        flags=re.IGNORECASE,
    )


def normalize_file(path: Path) -> tuple[bool, str | None]:
    try:
        raw = path.read_bytes()
    except Exception:
        return False, None
    enc = detect_declared_encoding(raw)
    if not enc:
        return False, None
    if enc in ("utf-8", "utf8"):
        return False, enc
    # Decode with declared encoding; fallback to latin-1 if unknown
    try:
        text = raw.decode(enc, errors="replace")
    except LookupError:
        text = raw.decode("latin-1", errors="replace")
    text = rewrite_decl_to_utf8(text)
    try:
        path.write_text(text, encoding="utf-8")
        return True, enc
    except Exception:
        return False, enc


def main() -> None:
    if not RSS_DIR.exists():
        return
    updated = 0
    checked = 0
    for country_dir in sorted(RSS_DIR.glob("*")):
        if not country_dir.is_dir():
            continue
        for xf in sorted(country_dir.glob("*.xml")):
            checked += 1
            changed, enc = normalize_file(xf)
            if changed:
                updated += 1
    print(f"[normalize-xml] Checked {checked} files, updated {updated} to UTF-8")


if __name__ == "__main__":
    main()
