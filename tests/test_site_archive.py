import json
from pathlib import Path

from echopress.identity import podcast_uid_for_feed_url
from echopress.site_archive import (
    podcast_sites,
    podcast_uid_for_site_slug,
    record_chart_payload,
    record_site_podcast,
    site_slug_for_podcast,
)


def test_two_site_observations_same_feed_share_global_uid(tmp_path: Path):
    feed = "https://Example.com/RSS.xml"
    first = record_site_podcast(
        "se",
        {"id": "111", "name": "One", "artistName": "A", "feedUrl": feed},
        root=tmp_path,
    )
    second = record_site_podcast(
        "se",
        {"id": "222", "name": "Two", "artistName": "B", "feedUrl": feed},
        root=tmp_path,
    )
    assert first["podcast_uid"] == second["podcast_uid"] == podcast_uid_for_feed_url(feed)

    files = list((tmp_path / "data" / "archive" / "canonical" / "podcasts").rglob("*.json"))
    assert len(files) == 1


def test_site_ref_is_separate_from_global_canonical(tmp_path: Path):
    pod = {"id": "123", "name": "Test Pod", "artistName": "Tester", "feedUrl": "https://x.test/rss"}
    rec = record_site_podcast("se", pod, root=tmp_path)
    uid = rec["podcast_uid"]
    site_slug = site_slug_for_podcast(pod)

    global_files = list((tmp_path / "data" / "archive" / "canonical" / "podcasts").rglob("*.json"))
    site_files = list(
        (tmp_path / "data" / "archive" / "canonical" / "sites" / "se").rglob("*.json")
    )
    assert len(global_files) == 1
    assert site_files

    global_doc = json.loads(global_files[0].read_text(encoding="utf-8"))
    assert global_doc["podcast_uid"] == uid
    assert "site_slug" not in global_doc

    membership = json.loads(
        (tmp_path / "data" / "indexes" / "sites" / "se" / "podcast_membership.json").read_text(
            encoding="utf-8"
        )
    )
    assert any(
        row["site_slug"] == site_slug and row["podcast_uid"] == uid
        for row in membership["podcasts"]
    )


def test_site_membership_lookup_helpers(tmp_path: Path):
    pod = {"id": "123", "name": "Test Pod", "artistName": "Tester", "feedUrl": "https://x.test/rss"}
    rec = record_site_podcast("se", pod, root=tmp_path)
    uid = rec["podcast_uid"]
    slug = rec["site_slug"]

    assert podcast_sites(uid, root=tmp_path) == ["se"]
    assert site_slug_for_podcast("se", uid, root=tmp_path) == slug
    assert podcast_uid_for_site_slug("se", slug, root=tmp_path) == uid


def test_chart_payload_records_rank_history_and_public_export(tmp_path: Path):
    payload = {
        "country": "se",
        "updated_at": "2026-06-29T13:12:18Z",
        "podcasts": [
            {
                "rank": 4,
                "id": "123",
                "name": "Test Pod",
                "artistName": "Tester",
                "feedUrl": "https://x.test/rss",
            }
        ],
    }

    record_chart_payload("se", payload, chart="top", root=tmp_path)
    record_chart_payload("se", payload, chart="top", root=tmp_path)

    slug = site_slug_for_podcast(payload["podcasts"][0])
    uid = podcast_uid_for_feed_url("https://x.test/rss")
    history_path = tmp_path / "data" / "indexes" / "sites" / "se" / "chart_history" / f"{slug}.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))

    assert history["site_slug"] == slug
    assert history["podcast_uid"] == uid
    assert history["latest"]["top"]["rank"] == 4
    assert history["series"]["top"] == [
        {
            "apple_collection_id": "123",
            "chart": "top",
            "date": "2026-06-29",
            "observed_at": "2026-06-29T13:12:18Z",
            "rank": 4,
            "site_slug": slug,
        }
    ]

    public_path = tmp_path / "site" / "data" / "chart_history" / "se" / f"{slug}.json"
    public_history = json.loads(public_path.read_text(encoding="utf-8"))
    assert public_history["latest"]["top"]["rank"] == 4

    chart_index = json.loads(
        (tmp_path / "data" / "indexes" / "sites" / "se" / "charts" / "top.json").read_text(
            encoding="utf-8"
        )
    )
    assert chart_index["podcasts"][0]["chart_history_key"] == slug


def test_chart_payload_appends_new_observation_for_same_rank(tmp_path: Path):
    first = {
        "country": "se",
        "updated_at": "2026-06-29T13:12:18Z",
        "podcasts": [
            {
                "rank": 4,
                "id": "123",
                "name": "Test Pod",
                "artistName": "Tester",
                "feedUrl": "https://x.test/rss",
            }
        ],
    }
    second = dict(first, updated_at="2026-06-30T13:12:18Z")

    record_chart_payload("se", first, chart="top", root=tmp_path)
    record_chart_payload("se", second, chart="top", root=tmp_path)

    slug = site_slug_for_podcast(first["podcasts"][0])
    history_path = tmp_path / "data" / "indexes" / "sites" / "se" / "chart_history" / f"{slug}.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))

    assert [point["rank"] for point in history["series"]["top"]] == [4, 4]
    assert [point["date"] for point in history["series"]["top"]] == [
        "2026-06-29",
        "2026-06-30",
    ]


def test_chart_payload_keeps_latest_observation_per_day(tmp_path: Path):
    first = {
        "country": "se",
        "updated_at": "2026-06-29T08:00:00Z",
        "podcasts": [
            {
                "rank": 4,
                "id": "123",
                "name": "Test Pod",
                "artistName": "Tester",
                "feedUrl": "https://x.test/rss",
            }
        ],
    }
    second = dict(first, updated_at="2026-06-29T18:00:00Z")
    second["podcasts"] = [dict(first["podcasts"][0], rank=2)]

    record_chart_payload("se", first, chart="top", root=tmp_path)
    record_chart_payload("se", second, chart="top", root=tmp_path)

    slug = site_slug_for_podcast(first["podcasts"][0])
    history_path = tmp_path / "data" / "indexes" / "sites" / "se" / "chart_history" / f"{slug}.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))

    assert history["series"]["top"] == [
        {
            "apple_collection_id": "123",
            "chart": "top",
            "date": "2026-06-29",
            "observed_at": "2026-06-29T18:00:00Z",
            "rank": 2,
            "site_slug": slug,
        }
    ]


def test_chart_payload_records_unresolved_apple_podcast_history(tmp_path: Path):
    payload = {
        "country": "se",
        "updated_at": "2026-06-29T13:12:18Z",
        "podcasts": [
            {
                "rank": 1,
                "id": "308339623",
                "name": "P3 Dokumentär",
                "artistName": "Sveriges Radio",
            }
        ],
    }

    record_chart_payload("se", payload, chart="top", root=tmp_path)

    slug = site_slug_for_podcast(payload["podcasts"][0])
    history_path = tmp_path / "data" / "indexes" / "sites" / "se" / "chart_history" / f"{slug}.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))

    assert history["podcast_uid"] is None
    assert history["apple_collection_id"] == "308339623"
    assert history["latest"]["top"]["rank"] == 1


def test_chart_payload_records_genre_rank_history(tmp_path: Path):
    payload = {
        "country": "se",
        "genre": "Komedi",
        "updated_at": "2026-06-29T13:12:18Z",
        "podcasts": [
            {
                "rank": 9,
                "id": "123",
                "name": "Test Pod",
                "artistName": "Tester",
                "feedUrl": "https://x.test/rss",
            }
        ],
    }

    record_chart_payload("se", payload, chart="genre", genre="Komedi", root=tmp_path)

    slug = site_slug_for_podcast(payload["podcasts"][0])
    history_path = tmp_path / "data" / "indexes" / "sites" / "se" / "chart_history" / f"{slug}.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))

    assert history["series_meta"]["genre:komedi"]["label"] == "Komedi"
    assert history["latest"]["genre:komedi"]["rank"] == 9
    assert history["series"]["genre:komedi"][0]["genre_slug"] == "komedi"
