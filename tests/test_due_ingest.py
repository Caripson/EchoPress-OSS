import json
from datetime import datetime, timezone
from pathlib import Path

from echopress.file_state import (
    append_due,
    compact_due_queue,
    due_queue_stats,
    feed_state_path,
    read_feed_state,
    write_feed_state,
)
from echopress.feeds import bootstrap_due_queue, ingest_due_feeds
from echopress.site_archive import record_site_podcast

NOW = datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc)
FEED = "https://example.com/rss"


def _seed_due(tmp_path: Path) -> str:
    pod = {"id": "123", "name": "Test Pod", "artistName": "Tester", "feedUrl": FEED}
    rec = record_site_podcast("se", pod, root=tmp_path)
    uid = rec["podcast_uid"]
    result = bootstrap_due_queue("se", now=NOW, root=tmp_path)
    assert result.scheduled == 1
    return uid


def test_bootstrap_due_creates_global_state_only(tmp_path: Path):
    uid = _seed_due(tmp_path)
    assert feed_state_path(uid, root=tmp_path).exists()
    assert not (tmp_path / "data" / "state" / "feeds" / "se").exists()


def test_bootstrap_due_if_needed_does_not_duplicate_relevant_due_rows(tmp_path: Path):
    uid = _seed_due(tmp_path)
    result = bootstrap_due_queue("se", now=NOW, root=tmp_path, if_needed=True)

    due_files = list((tmp_path / "data" / "state" / "due" / "global").rglob("*.jsonl"))
    total_lines = sum(len(path.read_text(encoding="utf-8").splitlines()) for path in due_files)
    assert result.due_entries_added == 0
    assert result.skipped_existing_state == 1
    assert total_lines == 1
    assert not (tmp_path / "data" / "state" / "feeds" / "se").exists()
    assert feed_state_path(uid, root=tmp_path).exists()


def test_bootstrap_due_if_needed_adds_overdue_feed_when_queue_missing(tmp_path: Path):
    pod = {"id": "123", "name": "Test Pod", "artistName": "Tester", "feedUrl": FEED}
    rec = record_site_podcast("se", pod, root=tmp_path)
    uid = rec["podcast_uid"]
    write_feed_state(
        uid, {"feed_url": FEED, "next_check_at": "2026-06-28T11:00:00Z"}, root=tmp_path
    )

    result = bootstrap_due_queue("se", now=NOW, root=tmp_path, if_needed=True)

    assert result.due_entries_added == 1
    stats = due_queue_stats(now=NOW, root=tmp_path)
    assert stats["total_rows"] == 1
    assert stats["due_rows"] == 1
    assert stats["unique_podcast_uids"] == 1


def test_due_stats_and_compact_dry_run_preserve_files(tmp_path: Path):
    uid = "abcdef"
    stale_due = datetime(2026, 6, 28, 10, 0, tzinfo=timezone.utc)
    write_feed_state(uid, {"next_check_at": "2026-06-28T11:00:00Z"}, root=tmp_path)
    path = append_due(uid, stale_due, root=tmp_path)
    before = path.read_text(encoding="utf-8")

    stats = due_queue_stats(now=NOW, root=tmp_path)
    result = compact_due_queue(before=NOW, root=tmp_path, dry_run=True)

    assert stats["total_rows"] == 1
    assert stats["stale_rows"] == 1
    assert result["rows_removed"] == 1
    assert path.read_text(encoding="utf-8") == before


def test_due_compact_default_rewrites_empty_file_without_delete(tmp_path: Path):
    uid = "abcdef"
    stale_due = datetime(2026, 6, 28, 10, 0, tzinfo=timezone.utc)
    write_feed_state(uid, {"next_check_at": "2026-06-28T11:00:00Z"}, root=tmp_path)
    path = append_due(uid, stale_due, root=tmp_path)

    result = compact_due_queue(before=NOW, root=tmp_path)

    assert result["rows_removed"] == 1
    assert result["files_emptied"] == 1
    assert result["files_removed"] == 0
    assert path.exists()
    assert path.read_text(encoding="utf-8") == ""


def test_due_compact_delete_empty_files_requires_explicit_flag(tmp_path: Path):
    uid = "abcdef"
    stale_due = datetime(2026, 6, 28, 10, 0, tzinfo=timezone.utc)
    write_feed_state(uid, {"next_check_at": "2026-06-28T11:00:00Z"}, root=tmp_path)
    path = append_due(uid, stale_due, root=tmp_path)

    result = compact_due_queue(before=NOW, root=tmp_path, delete_empty_files=True)

    assert result["rows_removed"] == 1
    assert result["files_removed"] == 1
    assert not path.exists()


def test_304_not_modified_does_not_dirty_episode_json(monkeypatch, tmp_path: Path):
    uid = _seed_due(tmp_path)

    def fake_get(*args, **kwargs):
        return 304, None, {"ETag": "abc"}

    monkeypatch.setattr("echopress.feeds._http_get_conditional", fake_get)
    result = ingest_due_feeds(batch_limit=10, now=NOW, root=tmp_path)

    assert result["summary"]["feeds_unchanged"] == 1
    assert result["dirty"]["episode_json"] == []
    state = read_feed_state(uid, root=tmp_path)
    assert state["last_checked_at"] == "2026-06-28T12:00:00Z"
    assert state["next_check_at"] > "2026-06-28T12:00:00Z"


def test_feed_failure_sets_backoff_and_appends_due(monkeypatch, tmp_path: Path):
    uid = _seed_due(tmp_path)

    def fake_get(*args, **kwargs):
        return 599, None, {}

    monkeypatch.setattr("echopress.feeds._http_get_conditional", fake_get)
    result = ingest_due_feeds(batch_limit=10, now=NOW, root=tmp_path)

    assert result["summary"]["feeds_failed"] == 1
    assert result["dirty"]["episode_json"] == []
    state = read_feed_state(uid, root=tmp_path)
    assert state["status"] == "failed"
    assert state["fail_count"] == 1
    assert state["next_check_at"] == "2026-06-28T13:00:00Z"


def test_updated_feed_writes_dirty_change(monkeypatch, tmp_path: Path):
    uid = _seed_due(tmp_path)
    rss = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss><channel><title>Test Pod RSS</title>
<item><guid>ep-1</guid><title>Episode One</title><pubDate>Sun, 28 Jun 2026 11:00:00 GMT</pubDate></item>
</channel></rss>"""

    def fake_get(*args, **kwargs):
        return 200, rss, {"ETag": "abc", "Last-Modified": "Sun, 28 Jun 2026 11:00:00 GMT"}

    monkeypatch.setattr("echopress.feeds._http_get_conditional", fake_get)
    result = ingest_due_feeds(batch_limit=10, now=NOW, root=tmp_path)

    assert result["summary"]["feeds_updated"] == 1
    assert result["summary"]["episodes_created"] == 1
    assert result["dirty"]["episode_json"] == [uid]
    change = json.loads(Path(result["change_log"]).read_text(encoding="utf-8"))
    assert change["dirty"]["episode_json"] == [uid]
