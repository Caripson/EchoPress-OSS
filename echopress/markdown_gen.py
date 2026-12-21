from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import yaml

from .config import load_settings
from .utils import load_authors, safe_write, now_iso


def _front_matter(data: dict[str, Any], author: str) -> str:
    title = data.get("seo_title") or "Podcast Review"
    tags = data.get("tags") or []
    description = data.get("meta_description") or ""
    date = data.get("date") or now_iso()
    fm = {
        "title": str(title),
        "date": date,
        "author": str(author),
        "type": "podcast",
        "tags": tags,
        "description": str(description),
    }
    yaml_str = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, default_flow_style=False)
    return f"---\n{yaml_str}---"


def _render_content(data: dict[str, Any]) -> str:
    review = data.get("review", "")
    takeaways = data.get("takeaways", [])
    quotes = data.get("quotes", [])
    excerpt = data.get("transcript_excerpt", "")

    parts: list[str] = [
        "\n",
        "## Review\n",
        review.strip() + "\n\n",
        "## Key Takeaways\n",
        *(f"- {t}\n" for t in takeaways),
        "\n## Quotes\n",
    ]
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

    if excerpt:
        parts.extend(["## Transcript Excerpt\n", f"{excerpt}\n"])
    return "".join(parts)


def generate_markdown(
    processed_dir: Path | None = None,
    posts_dir: Path | None = None,
) -> list[Path]:
    settings = load_settings()
    in_dir = processed_dir or settings.content_processed_dir
    out_dir = posts_dir or settings.posts_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    authors = load_authors(settings.site_dir)

    written: list[Path] = []
    for json_file in sorted(in_dir.glob("*.json")):
        data: dict[str, Any] = json.loads(json_file.read_text(encoding="utf-8"))
        slug = data.get("slug") or json_file.stem
        author = random.choice(authors)
        fm = _front_matter(data, author)
        body = _render_content(data)
        md = f"{fm}\n{body}\n"
        path = out_dir / f"{slug}.md"
        if safe_write(path, md):
            written.append(path)

    return written
