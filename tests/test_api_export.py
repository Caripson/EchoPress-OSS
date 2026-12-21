import json
from pathlib import Path

import pytest

from echopress.api_export import (
    abort_api_export,
    commit_api_export,
    export_api,
    export_api_for_podcasts,
)
from echopress.api_export import (
    read_api_export_manifest,
    read_api_export_state,
    write_api_export_state,
)
from echopress.changes import empty_feed_summary, write_global_change_log
from echopress.identity import podcast_uid_for_feed_url
from echopress.site_archive import record_feed_payload, site_slug_for_podcast


def test_api_export_writes_site_specific_episode_json(tmp_path: Path):
    feed = "https://example.com/rss"
    pod = {"id": "123", "name": "Test Pod", "artistName": "Tester", "feedUrl": feed}
    payload = {
        "podcast": pod,
        "feed": feed,
        "country": "se",
        "title": "Test Pod",
        "description": "Description",
        "image": None,
        "episodes": [
            {
                "guid": "ep-1",
                "title": "Episode 1",
                "description": "<p>Hello</p>",
                "pub_date": "2026-01-01T00:00:00Z",
                "slug": "episode-1",
            }
        ],
    }
    record_feed_payload("se", pod, feed, payload, root=tmp_path)
    static_episode = tmp_path / "site" / "content" / "123" / "test-pod" / "episodes"
    static_episode.mkdir(parents=True)
    (static_episode / "episode-1.se.md").write_text(
        "---\ntitle: Episode 1\n---\n", encoding="utf-8"
    )

    result = export_api("se", root=tmp_path)
    site_slug = site_slug_for_podcast(pod)
    path = tmp_path / "site" / "static" / "api" / "se" / "podcasts" / site_slug / "episodes.json"

    assert result.podcasts == 1
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert "schema_version" not in data
    assert data["podcast_uid"] == podcast_uid_for_feed_url(feed)
    assert data["site_key"] == "se"
    assert data["site_slug"] == site_slug
    assert data["updated_at"]
    assert isinstance(data["episodes"], list)
    assert data["episodes"][0]["guid"] == "ep-1"
    assert data["episodes"][0]["id"] == "episode-1"
    assert data["episodes"][0]["description"] == "Hello"
    assert data["episodes"][0]["published_at"] == "2026-01-01T00:00:00Z"
    assert data["episodes"][0]["page_url"] == "/123/test-pod/episodes/episode-1/"
    assert "feed_url" not in data


def test_dirty_api_export_writes_only_relevant_site_podcasts(tmp_path: Path):
    dirty_feed = "https://example.com/dirty.xml"
    clean_feed = "https://example.com/clean.xml"
    dirty_pod = {"id": "1", "name": "Dirty Pod", "feedUrl": dirty_feed}
    clean_pod = {"id": "2", "name": "Clean Pod", "feedUrl": clean_feed}
    record_feed_payload(
        "se",
        dirty_pod,
        dirty_feed,
        {"podcast": dirty_pod, "feed": dirty_feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    record_feed_payload(
        "se",
        clean_pod,
        clean_feed,
        {"podcast": clean_pod, "feed": clean_feed, "country": "se", "episodes": [{"guid": "c"}]},
        root=tmp_path,
    )
    dirty_uid = podcast_uid_for_feed_url(dirty_feed)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={
            "podcasts": [dirty_uid],
            "episode_json": [dirty_uid],
            "hugo_pages": [],
            "charts": [],
        },
        root=tmp_path,
    )

    result = export_api_for_podcasts("se", dirty_from="latest", root=tmp_path)

    dirty_slug = site_slug_for_podcast(dirty_pod)
    clean_slug = site_slug_for_podcast(clean_pod)
    assert result.podcasts == 1
    assert (
        tmp_path / "site" / "static" / "api" / "se" / "podcasts" / dirty_slug / "episodes.json"
    ).exists()
    assert not (
        tmp_path / "site" / "static" / "api" / "se" / "podcasts" / clean_slug / "episodes.json"
    ).exists()


def test_dirty_api_export_with_no_dirty_podcasts_exports_none(tmp_path: Path):
    feed = "https://example.com/clean.xml"
    pod = {"id": "2", "name": "Clean Pod", "feedUrl": feed}
    record_feed_payload(
        "se",
        pod,
        feed,
        {"podcast": pod, "feed": feed, "country": "se", "episodes": [{"guid": "c"}]},
        root=tmp_path,
    )
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [], "episode_json": [], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )

    result = export_api_for_podcasts("se", dirty_from="latest", root=tmp_path)

    clean_slug = site_slug_for_podcast(pod)
    assert result.podcasts == 0
    assert not (
        tmp_path / "site" / "static" / "api" / "se" / "podcasts" / clean_slug / "episodes.json"
    ).exists()


def test_dirty_since_last_success_stage_writes_manifest_without_moving_cursor(tmp_path: Path):
    dirty_feed = "https://example.com/dirty.xml"
    foreign_feed = "https://example.com/foreign.xml"
    dirty_pod = {"id": "1", "name": "Dirty Pod", "feedUrl": dirty_feed}
    foreign_pod = {"id": "9", "name": "Foreign Pod", "feedUrl": foreign_feed}
    record_feed_payload(
        "se",
        dirty_pod,
        dirty_feed,
        {"podcast": dirty_pod, "feed": dirty_feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    record_feed_payload(
        "us",
        foreign_pod,
        foreign_feed,
        {
            "podcast": foreign_pod,
            "feed": foreign_feed,
            "country": "us",
            "episodes": [{"guid": "f"}],
        },
        root=tmp_path,
    )
    dirty_uid = podcast_uid_for_feed_url(dirty_feed)
    foreign_uid = podcast_uid_for_feed_url(foreign_feed)
    write_api_export_state(
        "se",
        {
            "last_exported_global_run_id": "20260628T100000Z",
            "exported_run_ids": ["20260628T100000Z"],
        },
        root=tmp_path,
    )
    for run_id, dirty in [
        ("20260628T110000Z", [dirty_uid]),
        ("20260628T120000Z", [dirty_uid, foreign_uid]),
    ]:
        write_global_change_log(
            run_id=run_id,
            summary=empty_feed_summary(),
            dirty={"podcasts": dirty, "episode_json": dirty, "hugo_pages": [], "charts": []},
            root=tmp_path,
        )

    result = export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)

    state = read_api_export_state("se", root=tmp_path)
    manifest = read_api_export_manifest("se", root=tmp_path)
    assert result.podcasts == 1
    assert result.exported_run_ids == ["20260628T110000Z", "20260628T120000Z"]
    assert (
        result.manifest_path
        == tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export_pending.json"
    )
    assert state["last_exported_global_run_id"] == "20260628T100000Z"
    assert manifest["status"] == "pending"
    assert manifest["changes_run_ids"] == ["20260628T110000Z", "20260628T120000Z"]
    assert manifest["podcast_uids"] == [dirty_uid]
    assert len(manifest["files"]) == 1
    assert manifest["files"][0]["s3_key"].startswith("api/se/podcasts/")
    assert manifest["files"][0]["s3_key"].endswith("/episodes.json")


def test_api_export_commit_moves_cursor_after_stage(tmp_path: Path):
    dirty_feed = "https://example.com/dirty.xml"
    dirty_pod = {"id": "1", "name": "Dirty Pod", "feedUrl": dirty_feed}
    record_feed_payload(
        "se",
        dirty_pod,
        dirty_feed,
        {"podcast": dirty_pod, "feed": dirty_feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    dirty_uid = podcast_uid_for_feed_url(dirty_feed)
    write_api_export_state(
        "se",
        {
            "last_exported_global_run_id": "20260628T100000Z",
            "exported_run_ids": ["20260628T100000Z"],
        },
        root=tmp_path,
    )
    for run_id in ["20260628T110000Z", "20260628T120000Z"]:
        write_global_change_log(
            run_id=run_id,
            summary=empty_feed_summary(),
            dirty={
                "podcasts": [dirty_uid],
                "episode_json": [dirty_uid],
                "hugo_pages": [],
                "charts": [],
            },
            root=tmp_path,
        )
    export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)

    result = commit_api_export("se", root=tmp_path)

    state = read_api_export_state("se", root=tmp_path)
    assert state["last_exported_global_run_id"] == "20260628T120000Z"
    assert "20260628T110000Z" in state["exported_run_ids"]
    assert "20260628T120000Z" in state["exported_run_ids"]
    assert state["last_exported_podcast_uids"] == [dirty_uid]
    assert (
        result.state_path
        == tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export.json"
    )
    pending = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export_pending.json"
    manifest = json.loads(pending.read_text(encoding="utf-8"))
    assert result.manifest_path == pending
    assert manifest["status"] == "committed"
    assert manifest["committed_at"]
    archive_dir = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_exports"
    assert list(archive_dir.glob("*.json"))


def test_dirty_stage_can_be_retried_until_commit(tmp_path: Path):
    feed = "https://example.com/retry.xml"
    pod = {"id": "1", "name": "Retry Pod", "feedUrl": feed}
    record_feed_payload(
        "se",
        pod,
        feed,
        {"podcast": pod, "feed": feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    uid = podcast_uid_for_feed_url(feed)
    write_api_export_state("se", {"last_exported_global_run_id": "20260628T100000Z"}, root=tmp_path)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )

    first = export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)
    second = export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)

    assert first.exported_run_ids == ["20260628T120000Z"]
    assert second.exported_run_ids == ["20260628T120000Z"]
    assert (
        read_api_export_state("se", root=tmp_path)["last_exported_global_run_id"]
        == "20260628T100000Z"
    )


def test_noop_dirty_stage_can_be_committed(tmp_path: Path):
    write_api_export_state("se", {"last_exported_global_run_id": "20260628T100000Z"}, root=tmp_path)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [], "episode_json": [], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )

    staged = export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)
    committed = commit_api_export("se", root=tmp_path)

    state = read_api_export_state("se", root=tmp_path)
    assert staged.podcasts == 0
    assert staged.message == "no dirty API files staged"
    assert committed.exported_run_ids == ["20260628T120000Z"]
    assert state["last_exported_global_run_id"] == "20260628T120000Z"
    manifest = read_api_export_manifest("se", root=tmp_path)
    assert manifest["status"] == "committed"
    assert manifest["files"] == []


def test_abort_pending_api_export_does_not_move_cursor(tmp_path: Path):
    feed = "https://example.com/abort.xml"
    pod = {"id": "1", "name": "Abort Pod", "feedUrl": feed}
    record_feed_payload(
        "se",
        pod,
        feed,
        {"podcast": pod, "feed": feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    uid = podcast_uid_for_feed_url(feed)
    write_api_export_state("se", {"last_exported_global_run_id": "20260628T100000Z"}, root=tmp_path)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )
    export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)

    result = abort_api_export("se", root=tmp_path)

    assert (
        read_api_export_state("se", root=tmp_path)["last_exported_global_run_id"]
        == "20260628T100000Z"
    )
    pending = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export_pending.json"
    manifest = json.loads(pending.read_text(encoding="utf-8"))
    assert result.manifest_path == pending
    assert manifest["status"] == "aborted"
    assert manifest["aborted_at"]
    archive_dir = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_exports"
    assert list(archive_dir.glob("*.aborted.json"))


def test_next_stage_overwrites_finalized_pending_manifest(tmp_path: Path):
    feed = "https://example.com/overwrite.xml"
    pod = {"id": "1", "name": "Overwrite Pod", "feedUrl": feed}
    record_feed_payload(
        "se",
        pod,
        feed,
        {"podcast": pod, "feed": feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    uid = podcast_uid_for_feed_url(feed)
    write_api_export_state("se", {"last_exported_global_run_id": "20260628T100000Z"}, root=tmp_path)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )
    export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)
    commit_api_export("se", root=tmp_path)
    assert read_api_export_manifest("se", root=tmp_path)["status"] == "committed"
    write_global_change_log(
        run_id="20260628T130000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )

    export_api_for_podcasts("se", dirty_since_last_success=True, stage=True, root=tmp_path)

    manifest = read_api_export_manifest("se", root=tmp_path)
    assert manifest["status"] == "pending"
    assert manifest["changes_run_ids"] == ["20260628T130000Z"]


def test_api_export_seed_exports_all_se_podcasts_with_data_and_writes_cursor(tmp_path: Path):
    first_feed = "https://example.com/first.xml"
    second_feed = "https://example.com/second.xml"
    empty_feed = "https://example.com/empty.xml"
    first_pod = {"id": "1", "name": "First Pod", "feedUrl": first_feed}
    second_pod = {"id": "2", "name": "Second Pod", "feedUrl": second_feed}
    empty_pod = {"id": "3", "name": "Empty Pod", "feedUrl": empty_feed}
    for pod, feed, episodes in [
        (first_pod, first_feed, [{"guid": "first"}]),
        (second_pod, second_feed, [{"guid": "second"}]),
        (empty_pod, empty_feed, []),
    ]:
        record_feed_payload(
            "se",
            pod,
            feed,
            {"podcast": pod, "feed": feed, "country": "se", "episodes": episodes},
            root=tmp_path,
        )
    first_uid = podcast_uid_for_feed_url(first_feed)
    second_uid = podcast_uid_for_feed_url(second_feed)
    for run_id, uid in [
        ("20260628T110000Z", first_uid),
        ("20260628T120000Z", second_uid),
    ]:
        write_global_change_log(
            run_id=run_id,
            summary=empty_feed_summary(),
            dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
            root=tmp_path,
        )

    result = export_api_for_podcasts("se", seed=True, root=tmp_path)

    state = read_api_export_state("se", root=tmp_path)
    assert result.podcasts == 2
    assert sorted(result.exported_podcast_uids) == sorted([first_uid, second_uid])
    assert (
        result.state_path
        == tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export.json"
    )
    assert state["last_exported_global_run_id"] == "20260628T120000Z"
    assert state["exported_run_ids"] == ["20260628T110000Z", "20260628T120000Z"]
    assert sorted(state["last_exported_podcast_uids"]) == sorted([first_uid, second_uid])


def test_dirty_since_last_success_without_state_requires_explicit_seed(tmp_path: Path):
    old_feed = "https://example.com/old.xml"
    latest_feed = "https://example.com/latest.xml"
    old_pod = {"id": "1", "name": "Old Pod", "feedUrl": old_feed}
    latest_pod = {"id": "2", "name": "Latest Pod", "feedUrl": latest_feed}
    record_feed_payload(
        "se",
        old_pod,
        old_feed,
        {"podcast": old_pod, "feed": old_feed, "country": "se", "episodes": [{"guid": "old"}]},
        root=tmp_path,
    )
    record_feed_payload(
        "se",
        latest_pod,
        latest_feed,
        {
            "podcast": latest_pod,
            "feed": latest_feed,
            "country": "se",
            "episodes": [{"guid": "latest"}],
        },
        root=tmp_path,
    )
    old_uid = podcast_uid_for_feed_url(old_feed)
    latest_uid = podcast_uid_for_feed_url(latest_feed)
    for run_id, uid in [
        ("20260628T110000Z", old_uid),
        ("20260628T120000Z", latest_uid),
    ]:
        write_global_change_log(
            run_id=run_id,
            summary=empty_feed_summary(),
            dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
            root=tmp_path,
        )

    result = export_api_for_podcasts("se", dirty_since_last_success=True, root=tmp_path)

    assert result.podcasts == 0
    assert result.exported_podcast_uids == []
    assert result.message == "no API export cursor found; run make api-export-seed SITE=se first"
    assert not (tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export.json").exists()


def test_dirty_since_last_success_does_not_move_cursor_on_export_error(monkeypatch, tmp_path: Path):
    feed = "https://example.com/dirty.xml"
    pod = {"id": "1", "name": "Dirty Pod", "feedUrl": feed}
    record_feed_payload(
        "se",
        pod,
        feed,
        {"podcast": pod, "feed": feed, "country": "se", "episodes": [{"guid": "d"}]},
        root=tmp_path,
    )
    uid = podcast_uid_for_feed_url(feed)
    write_global_change_log(
        run_id="20260628T120000Z",
        summary=empty_feed_summary(),
        dirty={"podcasts": [uid], "episode_json": [uid], "hugo_pages": [], "charts": []},
        root=tmp_path,
    )
    write_api_export_state(
        "se",
        {"last_exported_global_run_id": "20260628T110000Z", "exported_run_ids": []},
        root=tmp_path,
    )
    state_path = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export.json"
    before = json.loads(state_path.read_text(encoding="utf-8"))

    def fail_write(path, payload):
        if str(path).endswith("episodes.json"):
            raise RuntimeError("write failed")
        raise AssertionError("cursor should not be written after episode export failure")

    monkeypatch.setattr("echopress.api_export.atomic_write_json", fail_write)
    with pytest.raises(RuntimeError):
        export_api_for_podcasts("se", dirty_since_last_success=True, root=tmp_path)

    after = json.loads(state_path.read_text(encoding="utf-8"))
    assert after == before
