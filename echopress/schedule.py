from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from statistics import median
from typing import Iterable

from .config import load_settings


@dataclass
class PodSchedule:
    podcast_id: str
    name: str
    genres: list[str]
    last_pub_hours: float | None
    median_interval_hours: float | None
    recommend_hourly: bool


def _parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def _compute_intervals_hours(pub_dates: list[str]) -> tuple[float | None, float | None]:
    times = [t for t in (_parse_iso(d) for d in pub_dates) if t is not None]
    if not times:
        return None, None
    times.sort(reverse=True)
    intervals: list[float] = []
    for i in range(len(times) - 1):
        dt = (times[i] - times[i + 1]).total_seconds() / 3600.0
        if dt > 0:
            intervals.append(dt)
    med = median(intervals) if intervals else None
    last_h = (datetime.now(timezone.utc) - times[0]).total_seconds() / 3600.0
    return med, last_h


def analyze_country(
    country: str, *, threshold_hours: float = 48.0, min_episodes: int = 3
) -> list[PodSchedule]:
    """Analyze episode cadences and recommend hourly incrementals.

    Uses local episode JSON under site/data/episodes.
    """
    settings = load_settings()
    ep_dir = settings.site_dir / "data" / "episodes"
    out: list[PodSchedule] = []
    for jf in sorted(ep_dir.glob("*.json")):
        try:
            data = __import__("json").loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if str(data.get("country")) != country:
            continue
        pod = data.get("podcast", {})
        eps = data.get("episodes", [])
        if len(eps) < min_episodes:
            med_h, last_h = _compute_intervals_hours([e.get("pub_date", "") for e in eps])
        else:
            med_h, last_h = _compute_intervals_hours([e.get("pub_date", "") for e in eps[:10]])
        genres = [str(g) for g in (pod.get("genres") or [])]
        # Heuristics: News or Daily content likely high cadence
        genre_signal = any(g.lower() in ("news", "nyheter") for g in genres)
        recommend = (
            (last_h is not None and last_h <= threshold_hours)
            or (med_h is not None and med_h <= threshold_hours)
            or genre_signal
        )
        out.append(
            PodSchedule(
                podcast_id=str(pod.get("id", "")),
                name=str(pod.get("name", jf.stem)),
                genres=genres,
                last_pub_hours=last_h,
                median_interval_hours=med_h,
                recommend_hourly=recommend,
            )
        )
    return out


def apply_frequent(country: str, items: Iterable[PodSchedule]) -> None:
    """Write recommended frequent podcasts to site/config/frequent.<country>.yml."""
    selected = [
        {"id": it.podcast_id, "name": it.name}
        for it in items
        if it.recommend_hourly and it.podcast_id
    ]
    settings = load_settings()
    path = settings.site_dir / "config" / f"frequent.{country}.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import yaml  # type: ignore

        text = yaml.safe_dump({"podcasts": selected}, sort_keys=False, allow_unicode=True)
    except Exception:
        import json

        text = json.dumps({"podcasts": selected}, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
