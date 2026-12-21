import json
from pathlib import Path

from echopress.charts import PodcastChartItem, update_charts
from echopress.taxonomy import write_taxonomy_documents


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _pod(pid: str, name: str, rank: int = 1) -> dict:
    return {
        "rank": rank,
        "id": pid,
        "name": name,
        "artistName": "Tester",
        "url": f"https://podcasts.apple.com/podcast/{pid}",
        "feedUrl": f"https://example.com/{pid}.rss",
        "genres": ["Nyheter"],
        "slug": name.lower().replace(" ", "-"),
    }


def test_partial_genre_update_merges_existing_data(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_json(
        tmp_path / "site" / "data" / "genre_ids" / "se.json",
        {"Nyheter": "1489", "Sport": "1545"},
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "se.json",
        {"country": "se", "updated_at": "old", "podcasts": [_pod("top-old", "Top Old")]},
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "genres" / "se" / "nyheter.json",
        {
            "country": "se",
            "genre": "Nyheter",
            "genre_slug": "nyheter",
            "updated_at": "old",
            "podcasts": [_pod("old", "Old News")],
        },
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "genres" / "se" / "sport.json",
        {
            "country": "se",
            "genre": "Sport",
            "genre_slug": "sport",
            "updated_at": "old",
            "podcasts": [_pod("sport-old", "Sport Old")],
        },
    )

    def fake_fetch(*, country: str, slug: str, limit: int):
        assert country == "se"
        assert slug == "news"
        return [
            PodcastChartItem(
                rank=1,
                id="new",
                name="New News",
                artistName="Tester",
                url="https://podcasts.apple.com/podcast/new",
                feedUrl="https://example.com/new.rss",
                genres=["Nyheter"],
                slug="new-news",
            )
        ]

    monkeypatch.setattr("echopress.charts.fetch_top_podcasts_by_genre_slug", fake_fetch)
    monkeypatch.setattr("echopress.charts._itunes_rss_top_by_genre", lambda **kwargs: [])
    monkeypatch.setattr("echopress.charts._itunes_search_by_genre", lambda **kwargs: [])

    result = update_charts(
        country="se",
        genre_limit=5,
        genres=["nyheter"],
        merge_existing=True,
        with_lookup=False,
    )

    top = json.loads((tmp_path / "site" / "data" / "charts" / "se.json").read_text())
    news = json.loads(
        (tmp_path / "site" / "data" / "charts" / "genres" / "se" / "nyheter.json").read_text()
    )
    sport = json.loads(
        (tmp_path / "site" / "data" / "charts" / "genres" / "se" / "sport.json").read_text()
    )

    assert result.path == tmp_path / "site" / "data" / "charts" / "se.json"
    assert result.changed is True
    assert result.changed_genres == ["Nyheter"]
    assert result.touched_podcast_ids == ["new"]
    assert result.touched_genres == ["Nyheter"]
    assert [pod["id"] for pod in news["podcasts"]] == ["new", "old"]
    assert [pod["rank"] for pod in news["podcasts"]] == [1, 2]
    assert [pod["id"] for pod in sport["podcasts"]] == ["sport-old"]
    assert [pod["id"] for pod in top["podcasts"]] == ["top-old"]

    result = update_charts(
        country="se",
        genre_limit=5,
        genres=["nyheter"],
        merge_existing=True,
        with_lookup=False,
    )
    state = json.loads(
        (tmp_path / "data" / "state" / "runs" / "sites" / "se" / "chart_update.json").read_text(
            encoding="utf-8"
        )
    )

    assert result.changed is False
    assert result.changed_genres == []
    assert state["changed"] is False


def test_partial_subgenre_update_writes_nested_category_chart(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    write_taxonomy_documents(
        {
            "26": {
                "subgenres": {
                    "1489": {
                        "id": "1489",
                        "name": "News",
                        "subgenres": {"1527": {"id": "1527", "name": "Politics"}},
                    }
                }
            }
        }
    )

    items = [
        PodcastChartItem(
            rank=i,
            id=str(i),
            name=f"Politics {i}",
            artistName="Tester",
            url=f"https://podcasts.apple.com/podcast/{i}",
            feedUrl=f"https://example.com/{i}.rss",
            genres=["Nyheter"],
            slug=f"politics-{i}",
        )
        for i in range(1, 17)
    ]

    monkeypatch.setattr("echopress.charts.fetch_top_podcasts_by_genre_slug", lambda **_: [])
    monkeypatch.setattr("echopress.charts._itunes_rss_top_by_genre", lambda **kwargs: items)
    monkeypatch.setattr("echopress.charts._itunes_search_by_genre", lambda **kwargs: [])

    result = update_charts(
        country="se",
        genre_limit=20,
        subgenres=["nyheter/politik"],
        merge_existing=True,
        with_lookup=False,
    )

    path = tmp_path / "site" / "data" / "charts" / "subgenres" / "se" / "nyheter" / "politik.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert result.changed_category_paths == ["nyheter/politik"]
    assert result.touched_category_paths == ["nyheter/politik"]
    assert payload["category_type"] == "subgenre"
    assert payload["genre"] == "Nyheter"
    assert payload["subgenre"] == "Politik"
    assert payload["seo_indexable"] is True
    assert len(payload["podcasts"]) == 16
