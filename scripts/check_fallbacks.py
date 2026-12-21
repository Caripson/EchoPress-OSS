#!/usr/bin/env python3
"""
Audit top-N Apple Podcasts per market to find entries that need a feed fallback.

- By default, fetches fresh charts and does iTunes lookup to get feedUrl.
- Optionally, can use local charts JSON (site/data/charts/<country>.json).
- Optionally, tries to parse each feed (limit=1) to validate access.

Outputs a concise report and can also save JSON to site/data/fallback_candidates.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from echopress.charts import enrich_with_feed_urls, fetch_top_podcasts
from echopress.config import load_settings
from echopress.feeds import parse_feed


@dataclass
class Candidate:
    country: str
    rank: int
    id: str
    name: str
    artistName: str
    feedUrl: str | None
    reason: str  # missing_feed_url | parse_failed | zero_items
    error: str | None = None


def _load_local_charts(country: str) -> list[dict[str, Any]]:
    settings = load_settings()
    path = settings.site_dir / "data" / "charts" / f"{country}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("podcasts", []))


def _human_line(c: Candidate) -> str:
    feed = c.feedUrl or "—"
    err = f" ({c.error})" if c.error else ""
    return f"{c.country}	#{c.rank}	{c.name}	{c.id}	{c.reason}	{feed}{err}"


def audit_market(
    country: str,
    limit: int,
    use_local_charts: bool,
    validate_parse: bool,
    delay: float,
) -> list[Candidate]:
    candidates: list[Candidate] = []
    if use_local_charts:
        items = _load_local_charts(country)
        # Populate minimal structure comparable to fetch_top_podcasts + enrich
        enriched = []
        for i, it in enumerate(items[:limit], start=1):
            enriched.append(
                {
                    "rank": int(it.get("rank", i)),
                    "id": str(it.get("id", "")),
                    "name": str(it.get("name", "")),
                    "artistName": str(it.get("artistName", "")),
                    "feedUrl": it.get("feedUrl"),
                }
            )
    else:
        items = [asdict(i) for i in fetch_top_podcasts(country=country, limit=limit)]
        # Apple rate limits; be gentle
        time.sleep(max(0.0, delay))
        enrich_with_feed_urls(items)  # mutates in place
        enriched = items

    # Evaluate candidates
    for it in enriched[:limit]:
        pid = str(it.get("id", ""))
        name = str(it.get("name", ""))
        artist = str(it.get("artistName", ""))
        rank = int(it.get("rank", 0))
        feed = it.get("feedUrl")
        if not feed:
            candidates.append(
                Candidate(
                    country=country,
                    rank=rank,
                    id=pid,
                    name=name,
                    artistName=artist,
                    feedUrl=None,
                    reason="missing_feed_url",
                )
            )
            continue
        if validate_parse:
            try:
                data = parse_feed(feed, limit=1)
                eps = data.get("episodes", [])
                if not eps:
                    candidates.append(
                        Candidate(
                            country=country,
                            rank=rank,
                            id=pid,
                            name=name,
                            artistName=artist,
                            feedUrl=feed,
                            reason="zero_items",
                        )
                    )
            except Exception as e:
                candidates.append(
                    Candidate(
                        country=country,
                        rank=rank,
                        id=pid,
                        name=name,
                        artistName=artist,
                        feedUrl=feed,
                        reason="parse_failed",
                        error=str(e),
                    )
                )
    return candidates


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser("check_fallbacks")
    ap.add_argument(
        "--countries",
        default="se",
        help="Comma-separated country codes (e.g., se,no,fi,dk)",
    )
    ap.add_argument("--limit", type=int, default=10, help="Top-N to audit")
    ap.add_argument(
        "--use-local-charts",
        action="store_true",
        help="Use site/data/charts/<country>.json instead of fetching from Apple",
    )
    ap.add_argument(
        "--validate-parse",
        action="store_true",
        help="Try parsing each feed (limit=1) to detect failures",
    )
    ap.add_argument(
        "--delay",
        type=float,
        default=0.2,
        help="Seconds to sleep before Apple lookup",
    )
    ap.add_argument(
        "--json-out",
        default="",
        help="Optional path to write JSON report (default: site/data/fallback_candidates.json)",
    )
    args = ap.parse_args(argv)

    countries = [c.strip() for c in args.countries.split(",") if c.strip()]
    all_candidates: list[Candidate] = []
    for c in countries:
        try:
            cand = audit_market(
                country=c,
                limit=args.limit,
                use_local_charts=args.use_local_charts,
                validate_parse=args.validate_parse,
                delay=args.delay,
            )
            all_candidates.extend(cand)
        except Exception as e:
            print(f"[warn] audit failed for {c}: {e}", file=sys.stderr)

    # Print human-readable summary
    if not all_candidates:
        print("No fallback candidates found.")
    else:
        print("country\trank\tname\tid\treason\tfeed")
        for c in sorted(all_candidates, key=lambda x: (x.country, x.rank)):
            print(_human_line(c))

    # Optionally write JSON
    out_path = args.json_out or "site/data/fallback_candidates.json"
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "candidates": [
            {
                "country": c.country,
                "rank": c.rank,
                "id": c.id,
                "name": c.name,
                "artistName": c.artistName,
                "feedUrl": c.feedUrl,
                "reason": c.reason,
                "error": c.error,
            }
            for c in all_candidates
        ]
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
