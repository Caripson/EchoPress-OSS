import json
from pathlib import Path

from echopress.file_state import atomic_write_json, write_feed_state
from echopress.local_scale import (
    check_local_scale_invariants,
    compare_local_scale_reports,
    write_local_scale_report,
)

UID = "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890"


def _write_membership_fixture(
    root: Path, *, uid: str = UID, feed_url: str = "https://feed.test/rss"
) -> None:
    atomic_write_json(
        root / "data" / "indexes" / "global" / "podcast_by_feed_hash.json",
        {"feedhash": uid},
    )
    atomic_write_json(
        root / "data" / "indexes" / "sites" / "se" / "podcast_by_slug.json",
        {
            "example-podcast": {
                "site_slug": "example-podcast",
                "podcast_uid": uid,
                "apple_collection_id": "123",
            }
        },
    )
    atomic_write_json(
        root / "data" / "indexes" / "sites" / "se" / "podcast_membership.json",
        {
            "schema_version": 1,
            "site_key": "se",
            "podcasts": [
                {
                    "site_slug": "example-podcast",
                    "podcast_uid": uid,
                    "feed_url": feed_url,
                    "title": "Example Podcast",
                    "visible": True,
                }
            ],
        },
    )
    atomic_write_json(
        root / "data" / "archive" / "canonical" / "podcasts" / uid[:2] / f"{uid}.json",
        {"podcast_uid": uid, "feed_url": feed_url},
    )


def _write_report(root: Path, run_id: str, **overrides):
    payload = {
        "site_key": "se",
        "run_id": run_id,
        "started_at": "2026-06-28T10:00:00Z",
        "finished_at": "2026-06-28T10:10:00Z",
        "chart_limit": 100,
        "genre_limit": 100,
        "batch_limit": 500,
        "global_podcast_files_count": 100,
        "site_membership_count": 100,
        "feed_state_count": 100,
        "due_rows_total": 100,
        "api_files_count": 100,
        "generated_content_files_count": 100,
        "public_files_count": 100,
        "public_size_bytes": 1000,
        "latest_global_changes_run": "20260628T100000Z",
        "api_export_cursor_run_id": "20260628T100000Z",
        "hugo_build_ok": True,
        "hugo_build_seconds": 10,
        "warnings": [],
    }
    payload.update(overrides)
    atomic_write_json(
        root / "data" / "state" / "runs" / "local_scale" / "se" / f"{run_id}.json", payload
    )


def test_scale_soak_script_is_safe_and_reentrant():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "local" / "se-scale-soak.sh"
    text = script.read_text(encoding="utf-8")

    assert script.exists()
    assert "timeout" not in text
    assert "pkill" not in text
    assert "killall" not in text
    assert "sleep 24" not in text
    assert 'make build SITE="$SITE"' in text
    assert "make local-scale-report" in text
    assert 'make local-scale-check SITE="$SITE"' in text
    assert text.count('make feeds-bootstrap-due-if-needed SITE="$SITE" LIMIT="$LIMIT"') == 2
    assert text.index('make current-export SITE="$SITE"') < text.rindex(
        'make feeds-bootstrap-due-if-needed SITE="$SITE" LIMIT="$LIMIT"'
    )
    assert "RUN_HUGO_SERVER" in text
    assert "FORCE" in text
    assert "aws s3" not in text
    assert "make deploy" not in text
    assert "--" + "db" not in text
    assert "D" + "B=" not in text


def test_makefile_has_minified_foreground_hugo_server():
    root = Path(__file__).resolve().parents[1]
    text = (root / "Makefile").read_text(encoding="utf-8")

    assert "hugo-server:" in text
    assert "local-scale-report:" in text
    assert "local-scale-compare:" in text
    assert "local-scale-check:" in text
    assert "server \\" in text
    assert "--minify" in text
    assert "--disableFastRender" in text
    assert "pkill" not in text
    assert "killall" not in text


def test_local_scale_report_writes_metrics_and_latest(tmp_path: Path):
    _write_membership_fixture(tmp_path)
    write_feed_state(UID, {"feed_url": "https://feed.test/rss"}, root=tmp_path)
    atomic_write_json(
        tmp_path
        / "site"
        / "static"
        / "api"
        / "se"
        / "podcasts"
        / "example-podcast"
        / "episodes.json",
        {"episodes": []},
    )
    (tmp_path / "site" / "content" / "pod" / "example.md").parent.mkdir(parents=True)
    (tmp_path / "site" / "content" / "pod" / "example.md").write_text("---\n", encoding="utf-8")
    (tmp_path / "site" / "public" / "index.html").parent.mkdir(parents=True)
    (tmp_path / "site" / "public" / "index.html").write_text("ok", encoding="utf-8")
    atomic_write_json(
        tmp_path / "data" / "archive" / "changes" / "global" / "20260628T100000Z.json",
        {"run_id": "20260628T100000Z"},
    )
    atomic_write_json(
        tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export.json",
        {"site_key": "se", "last_exported_global_run_id": "20260628T100000Z"},
    )

    first = write_local_scale_report("se", root=tmp_path, run_id="20260628T110000Z")
    second = write_local_scale_report("se", root=tmp_path, run_id="20260629T110000Z")

    assert first.failed is False
    assert second.payload["site_key"] == "se"
    assert second.payload["global_podcast_files_count"] == 1
    assert second.payload["site_membership_count"] == 1
    assert second.payload["feed_state_count"] == 1
    latest = json.loads(
        (tmp_path / "data" / "state" / "runs" / "local_scale" / "se" / "latest.json").read_text(
            encoding="utf-8"
        )
    )
    assert latest["run_count"] == 2
    assert latest["last_run_id"] == "20260629T110000Z"


def test_local_scale_compare_warns_on_large_drop_and_due_growth(tmp_path: Path):
    _write_report(tmp_path, "20260628T100000Z")
    _write_report(
        tmp_path,
        "20260629T100000Z",
        global_podcast_files_count=50,
        due_rows_total=20000,
    )

    result = compare_local_scale_reports("se", root=tmp_path)
    statuses = {(item.name, item.status) for item in result.checks}

    assert ("global-podcast-drop", "WARN") in statuses
    assert ("due-growth", "WARN") in statuses
    assert result.failed is False


def test_local_scale_compare_fails_when_latest_build_failed(tmp_path: Path):
    _write_report(tmp_path, "20260628T100000Z")
    _write_report(tmp_path, "20260629T100000Z", hugo_build_ok=False)

    result = compare_local_scale_reports("se", root=tmp_path)

    assert result.failed is True
    assert ("hugo-build", "FAIL") in {(item.name, item.status) for item in result.checks}


def test_local_scale_check_fails_per_site_state(tmp_path: Path):
    _write_membership_fixture(tmp_path)
    (tmp_path / "data" / "state" / "feeds" / "se").mkdir(parents=True)

    result = check_local_scale_invariants("se", root=tmp_path)

    assert result.failed is True
    assert ("per-site-feed-state", "FAIL") in {(item.name, item.status) for item in result.checks}


def test_local_scale_check_fails_missing_global_canonical(tmp_path: Path):
    _write_membership_fixture(tmp_path)
    (tmp_path / "data" / "archive" / "canonical" / "podcasts" / UID[:2] / f"{UID}.json").unlink()

    result = check_local_scale_invariants("se", root=tmp_path)

    assert result.failed is True
    assert ("membership-canonical", "FAIL") in {(item.name, item.status) for item in result.checks}


def test_local_scale_check_accepts_unresolved_membership(tmp_path: Path):
    atomic_write_json(
        tmp_path / "data" / "indexes" / "sites" / "se" / "podcast_membership.json",
        {
            "schema_version": 1,
            "site_key": "se",
            "podcasts": [{"site_slug": "unresolved", "podcast_uid": None, "visible": True}],
        },
    )

    result = check_local_scale_invariants("se", root=tmp_path)

    assert ("site-membership", "OK") in {(item.name, item.status) for item in result.checks}
    assert ("membership-canonical", "FAIL") not in {
        (item.name, item.status) for item in result.checks
    }
