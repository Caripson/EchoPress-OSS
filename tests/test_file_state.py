import json
from datetime import datetime, timezone
from pathlib import Path

from echopress.file_state import (
    append_due,
    atomic_write_json,
    feed_state_path,
    iter_due,
    read_feed_state,
    write_feed_state,
)


def test_atomic_write_json(tmp_path: Path):
    path = tmp_path / "nested" / "state.json"
    atomic_write_json(path, {"b": 2, "a": 1})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1, "b": 2}


def test_global_feed_state_read_write(tmp_path: Path):
    uid = "abcdef1234"
    state_path = write_feed_state(uid, {"etag": "abc"}, root=tmp_path)
    assert state_path == feed_state_path(uid, root=tmp_path)
    assert state_path == tmp_path / "data" / "state" / "feeds" / "global" / "ab" / f"{uid}.json"
    assert read_feed_state(uid, root=tmp_path)["etag"] == "abc"
    assert not (tmp_path / "data" / "state" / "feeds" / "se").exists()


def test_append_due_writes_global_due_queue(tmp_path: Path):
    due_at = datetime(2026, 6, 28, 15, 30, tzinfo=timezone.utc)
    path = append_due("abcdef", due_at, priority=80, root=tmp_path)
    assert (
        path
        == tmp_path / "data" / "state" / "due" / "global" / "2026" / "06" / "28" / "15" / "ab.jsonl"
    )


def test_iter_due_skips_stale_rows_and_dedupes(tmp_path: Path):
    uid = "abcdef"
    now = datetime(2026, 6, 28, 17, 0, tzinfo=timezone.utc)
    next_check = datetime(2026, 6, 28, 16, 30, tzinfo=timezone.utc)
    write_feed_state(uid, {"next_check_at": "2026-06-28T16:30:00Z"}, root=tmp_path)
    append_due(uid, datetime(2026, 6, 28, 15, 30, tzinfo=timezone.utc), priority=100, root=tmp_path)
    append_due(uid, next_check, priority=10, root=tmp_path)

    rows = iter_due(now=now, root=tmp_path)
    assert [row["podcast_uid"] for row in rows] == [uid]
    assert rows[0]["due_at"] == "2026-06-28T16:30:00Z"


def test_iter_due_skips_future_next_check(tmp_path: Path):
    uid = "abcdef"
    now = datetime(2026, 6, 28, 17, 0, tzinfo=timezone.utc)
    write_feed_state(uid, {"next_check_at": "2026-06-28T18:00:00Z"}, root=tmp_path)
    append_due(uid, datetime(2026, 6, 28, 17, 0, tzinfo=timezone.utc), root=tmp_path)

    assert iter_due(now=now, root=tmp_path) == []


def test_iter_due_respects_limit(tmp_path: Path):
    now = datetime(2026, 6, 28, 17, 0, tzinfo=timezone.utc)
    for idx in range(3):
        uid = f"ab{idx}"
        write_feed_state(uid, {"next_check_at": "2026-06-28T17:00:00Z"}, root=tmp_path)
        append_due(uid, now, priority=idx, root=tmp_path)

    assert iter_due(now=now, root=tmp_path, limit=0) == []
    rows = iter_due(now=now, root=tmp_path, limit=2)
    assert len(rows) == 2
