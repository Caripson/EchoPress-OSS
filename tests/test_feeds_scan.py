import json
from pathlib import Path

from echopress.feeds import update_feeds_from_charts


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_update_feeds_from_charts_can_scope_to_podcast_ids(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_json(
        tmp_path / "site" / "data" / "charts" / "se.json",
        {
            "country": "se",
            "podcasts": [
                {
                    "rank": 1,
                    "id": "1",
                    "name": "One",
                    "artistName": "Tester",
                    "feedUrl": "https://example.com/one.rss",
                },
                {
                    "rank": 2,
                    "id": "2",
                    "name": "Two",
                    "artistName": "Tester",
                    "feedUrl": "https://example.com/two.rss",
                },
            ],
        },
    )
    requested: list[str] = []
    rss = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss><channel><title>One RSS</title>
<item><guid>ep-1</guid><title>Episode One</title><pubDate>Sun, 28 Jun 2026 11:00:00 GMT</pubDate></item>
</channel></rss>"""

    def fake_get(url: str, **kwargs):
        requested.append(url)
        return 200, rss, {"ETag": "abc"}

    monkeypatch.setattr("echopress.feeds._http_get_conditional", fake_get)

    written = update_feeds_from_charts(
        country="se",
        per_podcast=1,
        delay_sec=0,
        max_workers=1,
        podcast_ids={"1"},
    )

    assert requested == ["https://example.com/one.rss"]
    assert len(written) == 1
    assert (tmp_path / "site" / "data" / "episodes" / "one-1.json").exists()
    assert not (tmp_path / "site" / "data" / "episodes" / "two-2.json").exists()


def test_shared_feed_reuses_rss_but_separates_hugo_inputs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    calls = []

    def rss(url, **kwargs):
        calls.append(url)
        return (
            200,
            b"""<rss><channel><title>One</title><item><guid>ep1</guid>
          <title>First</title><pubDate>Mon, 01 Jun 2026 10:00:00 GMT</pubDate>
          </item></channel></rss>""",
            {"ETag": "sample"},
        )

    monkeypatch.setattr("echopress.feeds._http_get_conditional", rss)
    for country in ("us", "se", "us"):
        pod = {"id": "1", "name": "One", "feedUrl": "https://example.org/shared.rss"}
        _write_json(
            tmp_path / f"site/data/charts/{country}.json",
            {"country": country, "podcasts": [{**pod, "genres": [country]}]},
        )
        update_feeds_from_charts(country=country, per_podcast=1, delay_sec=0, max_workers=1)

    files = sorted((tmp_path / "site/data/episodes").glob("*.json"))
    assert [f.name for f in files] == ["one-1.json", "us_one-1.json"]
    assert calls == ["https://example.org/shared.rss"]
    for file in files:
        payload = json.loads(file.read_text())
        assert payload["podcast"]["genres"] == [payload["country"]]
        assert payload["episodes"][0]["guid"] == "ep1"


def test_legacy_feed_path_respects_market_and_handles_corruption(tmp_path):
    import pytest
    from echopress.utils import episode_data_path

    old = tmp_path / "one-1.json"
    _write_json(old, {"country": "us"})
    assert episode_data_path(tmp_path, "one-1", "us") == old
    assert episode_data_path(tmp_path, "one-1", "se") == tmp_path / "se_one-1.json"
    old.write_text("invalid")
    assert episode_data_path(tmp_path, "one-1", "us") == tmp_path / "us_one-1.json"
    with pytest.raises(ValueError):
        episode_data_path(tmp_path, "one-1", "../us")
