from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .file_state import parse_datetime


def _latest_pub_date(result: dict[str, Any], feed_state: dict[str, Any]) -> datetime | None:
    direct = parse_datetime(str(result.get("latest_pub_date") or ""))
    if direct:
        return direct
    episodes = result.get("episodes") or []
    if episodes:
        newest = None
        for ep in episodes:
            if not isinstance(ep, dict):
                continue
            pub = parse_datetime(str(ep.get("pub_date") or ""))
            if pub and (newest is None or pub > newest):
                newest = pub
        if newest:
            return newest
    return parse_datetime(str(feed_state.get("latest_episode_pub_date") or ""))


def schedule_next_check(
    feed_state: dict[str, Any],
    result: dict[str, Any],
    now: datetime | None = None,
) -> datetime:
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    status = str(result.get("status") or "").lower()
    failed = bool(result.get("failed")) or status in {"failed", "failure", "error"}
    if failed:
        fail_count = int(result.get("fail_count") or feed_state.get("fail_count") or 1)
        hours_by_attempt = [1, 3, 12, 24, 24 * 7]
        hours = hours_by_attempt[min(max(fail_count, 1), len(hours_by_attempt)) - 1]
        return current + timedelta(hours=hours)

    update_class = str(result.get("update_class") or feed_state.get("update_class") or "").lower()
    if update_class in {"new", "hot"}:
        return current + timedelta(minutes=60)

    latest = _latest_pub_date(result, feed_state)
    if latest is None:
        return current + timedelta(days=7)

    age = current - latest.astimezone(timezone.utc)
    if age <= timedelta(hours=24):
        return current + timedelta(hours=2)
    if age <= timedelta(days=7):
        return current + timedelta(hours=12)
    if age <= timedelta(days=30):
        return current + timedelta(hours=24)
    if age <= timedelta(days=180):
        return current + timedelta(days=7)
    return current + timedelta(days=30)
