from datetime import datetime, timedelta, timezone

from echopress.scheduler import schedule_next_check

NOW = datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc)


def test_schedule_next_check_new_hot():
    assert schedule_next_check({}, {"update_class": "hot"}, NOW) == NOW + timedelta(minutes=60)


def test_schedule_next_check_active_and_cold():
    recent = {"latest_pub_date": "2026-06-28T00:00:00Z"}
    active = {"latest_pub_date": "2026-06-24T12:00:00Z"}
    cold = {"latest_pub_date": "2026-05-01T12:00:00Z"}
    stale = {"latest_pub_date": "2025-01-01T12:00:00Z"}

    assert schedule_next_check({}, recent, NOW) == NOW + timedelta(hours=2)
    assert schedule_next_check({}, active, NOW) == NOW + timedelta(hours=12)
    assert schedule_next_check({}, cold, NOW) == NOW + timedelta(days=7)
    assert schedule_next_check({}, stale, NOW) == NOW + timedelta(days=30)


def test_schedule_next_check_failure_backoff():
    assert schedule_next_check({}, {"failed": True, "fail_count": 1}, NOW) == NOW + timedelta(
        hours=1
    )
    assert schedule_next_check({}, {"failed": True, "fail_count": 3}, NOW) == NOW + timedelta(
        hours=12
    )
    assert schedule_next_check({}, {"failed": True, "fail_count": 99}, NOW) == NOW + timedelta(
        days=7
    )
