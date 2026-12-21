import json
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

from echopress.media_health import (
    MediaHealthPolicy,
    UrlCheckResult,
    check_url_head_then_range_get,
    media_health_state_path,
    read_media_health_state,
    run_media_health,
    select_media_health_podcasts,
    write_media_health_state,
)
from echopress.site_archive import record_feed_payload

NOW = datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc)


class FakeResponse:
    def __init__(self, status: int):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def getcode(self):
        return self.status


def _seed_podcast(tmp_path: Path, *, feed: str = "https://example.com/feed.xml") -> str:
    pod = {"id": "123", "name": "Media Pod", "feedUrl": feed}
    payload = {
        "podcast": pod,
        "feed": feed,
        "country": "se",
        "title": "Media Pod",
        "episodes": [
            {
                "guid": "ep-1",
                "title": "Episode 1",
                "pub_date": "2026-06-28T10:00:00Z",
                "audio_url": "https://media.example.com/ep-1.mp3",
            },
            {
                "guid": "ep-2",
                "title": "Episode 2",
                "pub_date": "2026-06-27T10:00:00Z",
                "audio_url": "https://media.example.com/ep-2.mp3",
            },
        ],
    }
    return str(record_feed_payload("se", pod, feed, payload, root=tmp_path)["podcast_uid"])


def test_url_check_head_200_is_ok(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request.get_method(), request.get_header("Range")))
        return FakeResponse(200)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = check_url_head_then_range_get("https://media.example.com/audio.mp3")

    assert result.status == "ok"
    assert result.method == "HEAD"
    assert calls == [("HEAD", None)]


def test_url_check_head_405_uses_range_get(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request.get_method(), request.get_header("Range")))
        if request.get_method() == "HEAD":
            raise urllib.error.HTTPError(request.full_url, 405, "no", {}, None)
        return FakeResponse(206)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = check_url_head_then_range_get("https://media.example.com/audio.mp3")

    assert result.status == "ok"
    assert result.method == "RANGE_GET"
    assert calls == [("HEAD", None), ("GET", "bytes=0-0")]


def test_url_check_head_404_is_failed_without_range(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.get_method())
        raise urllib.error.HTTPError(request.full_url, 404, "gone", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = check_url_head_then_range_get("https://media.example.com/missing.mp3")

    assert result.status == "failed"
    assert result.http_status == 404
    assert result.method == "HEAD"
    assert calls == ["HEAD"]


def test_url_check_head_timeout_range_timeout_is_transient(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request.get_method(), request.get_header("Range")))
        raise TimeoutError("timeout")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = check_url_head_then_range_get("https://media.example.com/slow.mp3")

    assert result.status == "transient_failure"
    assert result.method == "RANGE_GET"
    assert calls == [("HEAD", None), ("GET", "bytes=0-0")]


def test_media_health_dry_run_does_not_check_or_write(tmp_path: Path):
    uid = _seed_podcast(tmp_path)

    def fail_checker(*args, **kwargs):
        raise AssertionError("dry-run should not perform media HTTP checks")

    result = run_media_health(
        site_key="se",
        limit=5,
        dry_run=True,
        apply=False,
        root=tmp_path,
        now=NOW,
        checker=fail_checker,
    )

    assert result.selected_podcast_uids == [uid]
    assert result.summary["podcasts_checked"] == 0
    assert not media_health_state_path(uid, root=tmp_path).exists()


def test_media_health_smoke_style_check_does_not_write_without_apply(tmp_path: Path):
    uid = _seed_podcast(tmp_path)
    calls = []

    def checker(url, **kwargs):
        calls.append(url)
        return UrlCheckResult(url=url, status="ok", http_status=200, method="HEAD")

    result = run_media_health(
        site_key="se",
        limit=5,
        dry_run=False,
        apply=False,
        root=tmp_path,
        now=NOW,
        policy=MediaHealthPolicy(max_episodes=2),
        checker=checker,
    )

    assert result.summary["podcasts_checked"] == 1
    assert result.summary["episodes_checked"] == 2
    assert len(calls) == 3
    assert not media_health_state_path(uid, root=tmp_path).exists()


def test_media_health_apply_writes_global_state_and_changes(tmp_path: Path):
    uid = _seed_podcast(tmp_path)

    def ok_checker(url, **kwargs):
        return UrlCheckResult(url=url, status="ok", http_status=200, method="HEAD")

    result = run_media_health(
        site_key="se",
        limit=5,
        dry_run=False,
        apply=True,
        root=tmp_path,
        now=NOW,
        checker=ok_checker,
    )

    state_path = media_health_state_path(uid, root=tmp_path)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert (
        state_path
        == tmp_path / "data" / "state" / "media_health" / "global" / uid[:2] / f"{uid}.json"
    )
    assert state["podcast_status"] == "ok"
    assert state["episode_summary"]["checked"] == 2
    assert state["episode_summary"]["ok"] == 2
    assert not (tmp_path / "data" / "state" / "media_health" / "se").exists()
    assert result.changes_path
    changes = json.loads(result.changes_path.read_text(encoding="utf-8"))
    assert changes["scope"] == "media_health"
    assert changes["dirty"]["episode_json"] == []
    assert changes["dirty"]["podcasts"] == [uid]


def test_media_health_conservative_episode_gone_threshold(tmp_path: Path):
    uid = _seed_podcast(tmp_path)
    policy = MediaHealthPolicy(max_episodes=1, episode_gone_after=3)

    def gone_checker(url, **kwargs):
        if url.endswith(".xml"):
            return UrlCheckResult(url=url, status="ok", http_status=200, method="HEAD")
        return UrlCheckResult(url=url, status="failed", http_status=404, method="HEAD")

    for offset in range(2):
        run_media_health(
            site_key="se",
            limit=5,
            dry_run=False,
            apply=True,
            root=tmp_path,
            now=datetime(2026, 6, 28 + offset, 12, 0, tzinfo=timezone.utc),
            policy=policy,
            checker=gone_checker,
        )
    state = read_media_health_state(uid, root=tmp_path)
    episode = next(iter(state["episodes"].values()))
    assert episode["status"] == "failed"

    run_media_health(
        site_key="se",
        limit=5,
        dry_run=False,
        apply=True,
        root=tmp_path,
        now=datetime(2026, 6, 30, 12, 0, tzinfo=timezone.utc),
        policy=policy,
        checker=gone_checker,
    )

    state = read_media_health_state(uid, root=tmp_path)
    episode = next(iter(state["episodes"].values()))
    assert episode["status"] == "gone_candidate"


def test_media_health_retired_candidate_requires_repeated_feed_and_media_failures(tmp_path: Path):
    uid = _seed_podcast(tmp_path)
    policy = MediaHealthPolicy(max_episodes=2, episode_gone_after=2, podcast_retired_after=3)

    def failed_checker(url, **kwargs):
        return UrlCheckResult(url=url, status="failed", http_status=404, method="HEAD")

    for offset in range(3):
        run_media_health(
            site_key="se",
            limit=5,
            dry_run=False,
            apply=True,
            root=tmp_path,
            now=datetime(2026, 6, 28 + offset, 12, 0, tzinfo=timezone.utc),
            policy=policy,
            checker=failed_checker,
        )

    state = read_media_health_state(uid, root=tmp_path)
    assert state["podcast_status"] == "retired_candidate"
    assert state["consecutive_podcast_failures"] == 3


def test_media_health_repeated_feed_failure_without_media_failure_is_feed_failed(tmp_path: Path):
    uid = _seed_podcast(tmp_path)
    policy = MediaHealthPolicy(max_episodes=2, podcast_retired_after=3)

    def checker(url, **kwargs):
        if url.endswith(".xml"):
            return UrlCheckResult(url=url, status="failed", http_status=404, method="HEAD")
        return UrlCheckResult(url=url, status="ok", http_status=200, method="HEAD")

    for offset in range(3):
        run_media_health(
            site_key="se",
            limit=5,
            dry_run=False,
            apply=True,
            root=tmp_path,
            now=datetime(2026, 6, 28 + offset, 12, 0, tzinfo=timezone.utc),
            policy=policy,
            checker=checker,
        )

    state = read_media_health_state(uid, root=tmp_path)
    assert state["podcast_status"] == "feed_failed"
    assert state["episode_summary"]["ok"] == 2


def test_media_health_selection_respects_limit_and_staleness(tmp_path: Path):
    first_uid = _seed_podcast(tmp_path, feed="https://example.com/first.xml")
    second_uid = _seed_podcast(tmp_path, feed="https://example.com/second.xml")
    write_media_health_state(
        first_uid,
        {"checked_at": "2026-06-01T12:00:00Z", "podcast_status": "ok"},
        root=tmp_path,
    )
    write_media_health_state(
        second_uid,
        {"checked_at": "2026-01-01T12:00:00Z", "podcast_status": "ok"},
        root=tmp_path,
    )

    selected = select_media_health_podcasts(
        site_key="se",
        limit=1,
        now=NOW,
        root=tmp_path,
        policy=MediaHealthPolicy(recent_episode_days=0),
    )

    assert [row["podcast_uid"] for row in selected] == [second_uid]
