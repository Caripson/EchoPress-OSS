#!/usr/bin/env python3
"""
Export a subset of episode JSON files for "hot" podcasts that update frequently.

Heuristics:
- Always include podcasts listed in site/config/frequent.<country>.yml
- Include podcasts whose most recent episode pub_date is within the last --hours

Writes selected JSON files to an output directory suitable for S3 sync.
"""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Iterable


@dataclass
class Options:
    country: str
    hours: int
    out_dir: Path
    site_dir: Path
    limit: int | None


def _load_frequent_list(site_dir: Path, country: str) -> set[str]:
    try:
        import yaml  # type: ignore
    except Exception:
        return set()
    path = site_dir / "config" / f"frequent.{country}.yml"
    if not path.exists():
        return set()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return set()
    items = data.get("podcasts", []) or []
    out: set[str] = set()
    for it in items:
        pid = str(it.get("id", "")) if isinstance(it, dict) else str(it)
        if pid:
            out.add(pid)
    return out


def _iter_episode_json(site_dir: Path) -> Iterable[Path]:
    ep_dir = site_dir / "data" / "episodes"
    if not ep_dir.exists():
        return []
    return sorted(ep_dir.glob("*.json"))


def _parse_pub_date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        # Expect e.g. 2024-09-02T12:34:56Z or ISO with timezone
        if s.endswith("Z"):
            s = s.replace("Z", "+00:00")
        return datetime.fromisoformat(s).astimezone(timezone.utc)
    except Exception:
        return None


def select_hot(opts: Options) -> list[tuple[str, Path, dict]]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=opts.hours)
    frequent = _load_frequent_list(opts.site_dir, opts.country)
    selected: list[tuple[str, Path, dict]] = []
    for jf in _iter_episode_json(opts.site_dir):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if str(data.get("country", "")) != opts.country:
            continue
        podcast = data.get("podcast", {}) or {}
        pid = str(podcast.get("id", ""))
        if not pid:
            continue
        # Always include frequent list
        include = pid in frequent
        # Or include if most recent episode is within the cutoff window
        if not include:
            eps = data.get("episodes", []) or []
            if eps:
                pub = _parse_pub_date(str(eps[0].get("pub_date")))
                if pub and pub >= cutoff:
                    include = True
        if include:
            selected.append((pid, jf, data))
        if opts.limit and len(selected) >= opts.limit:
            break
    return selected


def export(opts: Options) -> int:
    items = select_hot(opts)
    out_base = opts.out_dir / opts.country
    out_base.mkdir(parents=True, exist_ok=True)
    index: list[dict] = []
    for _, src, data in items:
        dst = out_base / src.name
        shutil.copy2(src, dst)
        podcast = data.get("podcast", {}) or {}
        index.append(
            {
                "id": str(podcast.get("id", "")),
                "slug": str(podcast.get("slug", "")),
                "name": podcast.get("name"),
                "artistName": podcast.get("artistName"),
                "json": dst.name,
            }
        )
    (out_base / "index.json").write_text(
        json.dumps(
            {"country": opts.country, "count": len(index), "podcasts": index},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[hot-json] Exported {len(index)} files to {out_base}")
    return len(index)


def main() -> None:
    ap = argparse.ArgumentParser(description="Export hot episode JSON files for S3")
    ap.add_argument("--country", default="se")
    ap.add_argument("--hours", type=int, default=36)
    ap.add_argument("--site-dir", default="site")
    ap.add_argument("--out-dir", default="build/hot-json")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    opts = Options(
        country=str(args.country),
        hours=int(args.hours),
        site_dir=Path(args.site_dir).resolve(),
        out_dir=Path(args.out_dir).resolve(),
        limit=(None if int(args.limit) <= 0 else int(args.limit)),
    )
    export(opts)


if __name__ == "__main__":
    main()
