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
