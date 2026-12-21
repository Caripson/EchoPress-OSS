from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from .config import load_settings
from .utils import episode_data_path, slugify


def ascii_slug(value: str) -> str:
    s = value.strip().lower()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-+", "-", s)
    return s.strip("-")


def print_slug_report(country: str = "se", per_podcast: int = 2) -> None:
    settings = load_settings()
    charts_path = settings.site_dir / "data" / "charts" / f"{country}.json"
    if not charts_path.exists():
        print(f"No charts file at {charts_path}; run charts fetch first.")
        return
    charts = json.loads(charts_path.read_text(encoding="utf-8"))
    podcasts = charts.get("podcasts", [])
    print(f"== Slug check (country={country}) ==")
    for pod in podcasts[: per_podcast or 1]:
        name = str(pod.get("name", ""))
        pid = str(pod.get("id", ""))
        pslug = ascii_slug(name)
        print(f"POD  id={pid}  name={name!r}  slug={pslug}")
        ep_file = episode_data_path(
            settings.site_dir / "data" / "episodes", slugify(f"{name}-{pid}"), country
        )
        if ep_file.exists():
            data: dict[str, Any] = json.loads(ep_file.read_text(encoding="utf-8"))
            for ep in data.get("episodes", [])[: per_podcast or 1]:
                title = str(ep.get("title", ""))
                eslug = ascii_slug(title)
                print(f"  EP  guid={ep.get('guid','')!s}  title={title!r}  slug={eslug}")
        else:
            print(f"  (no episode JSON at {ep_file})")
