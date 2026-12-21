from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9\-\s]+", "", value)
    value = re.sub(r"[\s_]+", "-", value)
    value = re.sub(r"-+", "-", value)
    return value.strip("-")


def episode_data_path(directory: Path, slug: str, country: str) -> Path:
    """Keep the original Swedish keys and isolate other markets in Hugo's flat data map."""
    if not re.fullmatch(r"[a-z0-9-]+", country):
        raise ValueError(f"Invalid country key {country!r}")
    # slugify never produces '_', so these keys cannot shadow unprefixed slugs.
    scoped = directory / f"{country}_{slug}.json"
    legacy = directory / f"{slug}.json"
    if scoped.exists():
        return scoped
    if legacy.exists():
        # Keep updating a pre-multisite file in place only for its original market.
        try:
            payload = json.loads(legacy.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and (payload.get("country") or "se") == country:
                return legacy
        except (OSError, ValueError):
            pass
        return scoped
    return legacy if country == "se" else scoped


def safe_write(path: Path, content: str) -> bool:
    """Write text only if it differs from existing content.

    Returns True when the file was written, False when skipped.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8")
    try:
        if path.exists():
            try:
                stat = path.stat()
            except OSError:
                stat = None
            if stat and stat.st_size == len(data):
                with path.open("rb") as existing:
                    if existing.read() == data:
                        return False
    except FileNotFoundError:
        pass
    except OSError:
        # If reading fails, fall back to writing the new content.
        pass
    with path.open("wb") as fh:
        fh.write(data)
    return True


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def dump_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_authors(site_dir: Path) -> list[str]:
    import yaml  # type: ignore

    authors_file = site_dir / "data" / "authors.yaml"
    if not authors_file.exists():
        return ["EchoPress Editorial"]
    data = yaml.safe_load(authors_file.read_text(encoding="utf-8")) or {}
    authors = [a.get("name") for a in data.get("authors", []) if a.get("name")]
    return authors or ["EchoPress Editorial"]


def sanitize_html(html: str) -> str:
    """Minimal sanitizer: strip scripts/iframes and inline event/style attributes.

    This is not a full sanitizer, but sufficient to remove risky/annoying markup
    commonly present in podcast descriptions.
    """
    if not html:
        return ""
    # Remove script/iframe blocks
    html = re.sub(r"<\s*(script|iframe)[^>]*>.*?<\s*/\s*\1\s*>", "", html, flags=re.I | re.S)
    # Remove inline event handlers like onclick="..."
    html = re.sub(r"\s+on[a-z]+\s*=\s*\"[^\"]*\"", "", html, flags=re.I)
    html = re.sub(r"\s+on[a-z]+\s*=\s*'[^']*'", "", html, flags=re.I)
    # Remove inline styles
    html = re.sub(r"\s+style\s*=\s*\"[^\"]*\"", "", html, flags=re.I)
    html = re.sub(r"\s+style\s*=\s*'[^']*'", "", html, flags=re.I)
    return html


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(value: str | None) -> str:
    """Extract text from publisher HTML, preserving spaces between elements."""
    parser = _PlainText()
    parser.feed(value or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def ascii_slug(value: str) -> str:
    try:
        import unicodedata  # lazy
    except Exception:  # pragma: no cover
        unicodedata = None
    s = value.strip().lower()
    if unicodedata:
        s = unicodedata.normalize("NFKD", s)
        s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-+", "-", s)
    return s.strip("-")
