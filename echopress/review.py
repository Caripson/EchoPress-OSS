from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from . import db
from .config import load_settings
from .utils import dump_json, now_iso, read_text, slugify

PROMPT = "\n".join(
    [
        "You are a precise, neutral podcast reviewer.",
        "Given a transcript, return ONLY a JSON object with:",
        "- review: 1–2 paragraphs, neutral tone",
        "- takeaways: 5–8 concise bullet points",
        "- quotes: 3–5 quotes with optional timestamps (fields: text; speaker?; timestamp?)",
        "- tags: 5–10 SEO tags (lowercase, hyphenated)",
        "- seo_title: <=60 characters",
        "- meta_description: <=155 characters",
        "Do not include any surrounding text.",
    ]
)


def _call_openai(model: str, transcript: str) -> dict[str, Any]:
    try:
        from openai import OpenAI  # type: ignore

        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        resp = client.chat.completions.create(
            model=model,
            temperature=0.3,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": PROMPT.strip()},
                {
                    "role": "user",
                    "content": (
                        "Return JSON for this transcript. Transcript begins:\n" + transcript
                    ),
                },
            ],
        )
        content = resp.choices[0].message.content or "{}"
        return json.loads(content)
    except Exception as exc:  # pragma: no cover - network/runtime error path
        raise RuntimeError(f"OpenAI call failed: {exc}")


def review_all(raw_dir: Path | None = None, processed_dir: Path | None = None) -> list[Path]:
    settings = load_settings()
    raw_root = raw_dir or settings.content_raw_dir
    out_root = processed_dir or settings.content_processed_dir

    if not raw_root.exists():
        raise SystemExit(f"Raw directory not found: {raw_root}")

    written: list[Path] = []

    for output in raw_root.rglob("output.txt"):
        transcript = read_text(output)
        parent = output.parent
        # Heuristics for slug/date from folder names
        title_hint = parent.name.replace("_", " ")
        slug = slugify(title_hint) or slugify(parent.as_posix())
        processed = out_root / f"{slug}.json"
        if processed.exists():
            written.append(processed)
            continue

        data = _call_openai(settings.model, transcript)
        record = {
            "slug": slug,
            "date": now_iso(),
            "review": data.get("review", ""),
            "takeaways": data.get("takeaways", []),
            "quotes": data.get("quotes", []),
            "tags": data.get("tags", []),
            "seo_title": data.get("seo_title", ""),
            "meta_description": data.get("meta_description", ""),
            "transcript_excerpt": transcript[:1200],
        }
        dump_json(processed, record)
        # Optional: If we can map slug back to an episode GUID in DB, mark reviewed.
        try:
            # We stored slug per episode; if unique, update reviewed_at.
            with db.connect() as con:
                cur = con.execute("SELECT guid FROM episodes WHERE slug = ?", (slug,))
                row = cur.fetchone()
                if row and row[0]:
                    db.mark_episode_reviewed(row[0], str(processed), now_iso())
        except Exception:
            pass
        written.append(processed)

    return written
