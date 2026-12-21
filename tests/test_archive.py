import json
from pathlib import Path

from echopress.archive import export_current, promote_current_to_canonical, update_archive


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_archive_promote_and_export_current(monkeypatch, tmp_path: Path):
    site = tmp_path / "site"
    chart = {
        "country": "se",
        "updated_at": "2026-01-01T00:00:00Z",
        "podcasts": [
            {
                "rank": 1,
                "id": "123",
                "name": "Testpod",
                "artistName": "Tester",
                "slug": "testpod",
                "genres": ["Komedi"],
            }
        ],
    }
    episodes = {
        "podcast": {"id": "123", "name": "Testpod", "artistName": "Tester", "slug": "testpod"},
        "feed": "https://example.com/rss",
        "country": "se",
        "episodes": [
            {
                "guid": "ep-1",
                "title": "Episode One",
                "pub_date": "2026-01-01T00:00:00Z",
                "slug": "episode-one",
            }
        ],
    }
    _write_json(site / "data" / "charts" / "se.json", chart)
    _write_json(site / "data" / "episodes" / "testpod-123.json", episodes)
    monkeypatch.chdir(tmp_path)

    entries = promote_current_to_canonical("se", "20260101T000000Z")
    assert {e.status for e in entries} == {"created"}

    (site / "data" / "charts" / "se.json").unlink()
    (site / "data" / "episodes" / "testpod-123.json").unlink()
    res = export_current("se")

    assert res.charts == 1
    assert res.podcasts == 1
    assert (site / "data" / "charts" / "se.json").exists()
    assert (site / "data" / "episodes" / "testpod-123.json").exists()


def test_export_current_can_scope_podcasts_and_genres(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    canonical = tmp_path / "data" / "archive" / "canonical" / "se"
    _write_json(canonical / "charts.json", {"country": "se", "podcasts": []})
    _write_json(canonical / "genres" / "nyheter.json", {"country": "se", "genre": "Nyheter"})
    _write_json(canonical / "genres" / "sport.json", {"country": "se", "genre": "Sport"})
    _write_json(
        canonical / "podcasts" / "1.json",
        {"country": "se", "podcast": {"id": "1", "name": "One"}, "episodes": []},
    )
    _write_json(
        canonical / "podcasts" / "2.json",
        {"country": "se", "podcast": {"id": "2", "name": "Two"}, "episodes": []},
    )

    res = export_current("se", clean=False, genres=["nyheter"], podcast_ids=["1"])

    assert res.charts == 1
    assert res.genres == 1
    assert res.podcasts == 1
    assert (tmp_path / "site" / "data" / "charts" / "se.json").exists()
    assert (tmp_path / "site" / "data" / "charts" / "genres" / "se" / "nyheter.json").exists()
    assert not (tmp_path / "site" / "data" / "charts" / "genres" / "se" / "sport.json").exists()
    assert (tmp_path / "site" / "data" / "episodes" / "one-1.json").exists()
    assert not (tmp_path / "site" / "data" / "episodes" / "two-2.json").exists()


def test_export_current_can_scope_subgenres(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    canonical = tmp_path / "data" / "archive" / "canonical" / "se"
    _write_json(canonical / "charts.json", {"country": "se", "podcasts": []})
    _write_json(
        canonical / "subgenres" / "nyheter" / "politik.json",
        {"country": "se", "category_path": "nyheter/politik", "subgenre": "Politik"},
    )
    _write_json(
        canonical / "subgenres" / "nyheter" / "tekniknyheter.json",
        {
            "country": "se",
            "category_path": "nyheter/tekniknyheter",
            "subgenre": "Tekniknyheter",
        },
    )

    res = export_current("se", clean=False, subgenres=["nyheter/politik"])

    assert res.charts == 1
    assert res.subgenres == 1
    assert (
        tmp_path / "site" / "data" / "charts" / "subgenres" / "se" / "nyheter" / "politik.json"
    ).exists()
    assert not (
        tmp_path
        / "site"
        / "data"
        / "charts"
        / "subgenres"
        / "se"
        / "nyheter"
        / "tekniknyheter.json"
    ).exists()


def test_archive_keeps_previous_canonical_when_new_episode_list_is_empty(
    monkeypatch, tmp_path: Path
):
    site = tmp_path / "site"
    monkeypatch.chdir(tmp_path)
    previous = {
        "podcast": {"id": "123", "name": "Testpod", "artistName": "Tester", "slug": "testpod"},
        "feed": "https://example.com/rss",
        "country": "se",
        "episodes": [{"guid": "ep-1", "title": "Episode One"}],
    }
    empty = {
        "podcast": {"id": "123", "name": "Testpod", "artistName": "Tester", "slug": "testpod"},
        "feed": "https://example.com/rss",
        "country": "se",
        "episodes": [],
    }
    _write_json(
        tmp_path / "data" / "archive" / "canonical" / "se" / "charts.json",
        {"country": "se", "podcasts": []},
    )
    _write_json(
        tmp_path / "data" / "archive" / "canonical" / "se" / "podcasts" / "123.json",
        previous,
    )
    _write_json(site / "data" / "charts" / "se.json", {"country": "se", "podcasts": []})
    _write_json(site / "data" / "episodes" / "testpod-123.json", empty)

    res = update_archive(country="se", run_id="20260101T000000Z", fetch=False)

    podcast_entries = [e for e in res.entries if e.entity_type == "podcast"]
    assert len(podcast_entries) == 1
    assert podcast_entries[0].status == "fallback"
    canonical = json.loads(
        (tmp_path / "data" / "archive" / "canonical" / "se" / "podcasts" / "123.json").read_text(
            encoding="utf-8"
        )
    )
    assert canonical["episodes"] == previous["episodes"]


def test_archive_change_log_records_updates(monkeypatch, tmp_path: Path):
    site = tmp_path / "site"
    monkeypatch.chdir(tmp_path)
    _write_json(
        site / "data" / "charts" / "se.json",
        {"country": "se", "podcasts": [{"id": "1", "name": "A"}]},
    )

    first = update_archive(country="se", run_id="20260101T000000Z", fetch=False)
    assert first.change_log.exists()

    _write_json(
        site / "data" / "charts" / "se.json",
        {"country": "se", "podcasts": [{"id": "1", "name": "B"}]},
    )
    second = update_archive(country="se", run_id="20260101T010000Z", fetch=False)
    data = json.loads(second.change_log.read_text(encoding="utf-8"))
    chart = next(e for e in data["entities"] if e["type"] == "chart")

    assert chart["status"] == "updated"
    assert chart["diff"]
