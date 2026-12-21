from __future__ import annotations

import io
import json
from unittest.mock import Mock

import pytest

from echopress import demo
from echopress.charts import PodcastChartItem


def chart_item(n: int) -> PodcastChartItem:
    return PodcastChartItem(
        rank=n,
        id=str(n),
        name=f"Röster {n}",
        artistName="Example Radio",
        genres=["Teknik"],
        url="https://podcasts.apple.com/",
        feedUrl=f"https://feeds.acast.com/example-{n}",
        artworkUrl="https://is1-ssl.mzstatic.com/example.png",
    )


def rss(n: int = 4) -> bytes:
    entries = [f"""<item>
          <title>Avsnitt {k} &amp; gäster</title>
          <guid>episode-{k}</guid>
          <enclosure url="https://audio.example.org/{k}.mp3"/>
          <pubDate>Sun, 20 Dec 2026 09:00:00 GMT</pubDate>
          <description><![CDATA[<em>Text</em> <script>alert('hidden')</script>]]></description>
        </item>""" for k in range(n)]
    return (
        "<rss><channel><title>Test</title><description>Kontakt <b>redacted@example.org</b> "
        "https://example.org/private</description>" + "".join(entries) + "</channel></rss>"
    ).encode()


@pytest.fixture
def chart(monkeypatch):
    items = [chart_item(n) for n in range(1, 25)]
    discovery = Mock(return_value=items)
    monkeypatch.setattr(demo.charts, "fetch_top_podcasts", discovery)
    monkeypatch.setattr(demo.charts, "enrich_with_feed_urls", lambda items: None)
    monkeypatch.setattr(demo, "_download", lambda url: rss())
    return items, discovery


def test_collect_shows_enforces_global_limit_and_cleans_rss(tmp_path, chart):
    _, discovery = chart
    shows = demo.collect_shows(tmp_path)
    discovery.assert_called_once_with("se", 20)
    assert len(shows) == 20
    assert list(shows)[0] == "roster-1-1"
    for show in shows.values():
        params = show["params"]
        assert len(params["episodes"]) == 3
        assert params["episodes"][0]["title"] == "Avsnitt 0 & gäster"
        assert params["episodes"][0]["summary"] == "Text"
        assert params["episodes"][0]["date"] == "2026-12-20T09:00:00Z"
        assert params["intro"] == "Kontakt"
        assert "feedUrl" not in json.dumps(show)
        assert "episode-3" not in json.dumps(show)


def test_collect_shows_filters_duplicates_and_exclusions(tmp_path, chart):
    items, _ = chart
    items[1].id = "1"
    items[2].feedUrl = items[0].feedUrl + "#fragment"
    items[3].id = "../../outside"
    items[4].feedUrl = ""
    items[5].feedUrl = ""
    config = tmp_path / "config"
    config.mkdir()
    (config / "feed_overrides.se.yml").write_text(
        "podcasts:\n  - id: 5\n    feedUrl: https://api.sr.se/rss/example"
    )
    (config / "exclusions.se.yml").write_text(
        "podcasts:\n  - id: 7\nepisodes:\n  - guid: episode-0"
    )
    shows = demo.collect_shows(tmp_path)
    assert len(shows) == 15
    assert "roster-5-5" in shows and "roster-6-6" not in shows
    assert "roster-7-7" not in shows and "roster-21-21" not in shows
    assert len(shows["roster-5-5"]["params"]["episodes"]) == 2


def test_bad_feeds_do_not_replace_previous_deployment(tmp_path, chart, monkeypatch):
    monkeypatch.setattr(demo, "_download", lambda url: b"<invalid")
    with pytest.raises(RuntimeError, match="Too few"):
        demo.collect_shows(tmp_path)


def test_unsupported_show_is_skipped_without_exposing_url(chart, tmp_path, monkeypatch, capsys):
    def fetch(url):
        if url.endswith("-1"):
            raise OSError("private")
        return b"<rss/>" if url.endswith("-2") else rss()

    monkeypatch.setattr(demo, "_download", fetch)
    shows = demo.collect_shows(tmp_path)
    assert len(shows) == 18
    assert "private" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "unsafe",
    [
        "file:///etc/hosts",
        "http://feeds.acast.com/example",
        "https://localhost/example",
        "https://127.0.0.1/example",
        "https://feeds.acast.com:8080/example",
        "https://feeds.acast.com:bad/example",
        "https://feeds.acast.com.evil.example/example",
        "https://user:pass@feeds.acast.com/example",
        "https://feeds.acast.com/example?token=redacted",
        "https://feeds.acast.com/space here",
    ],
)
def test_feed_and_redirect_must_both_be_approved(unsafe):
    with pytest.raises(ValueError, match="Unapproved"):
        demo._download(unsafe)
    with pytest.raises(ValueError, match="Unapproved"):
        demo._FeedRedirect().redirect_request(None, None, 301, "", {}, unsafe)


def test_approved_feed_redirect():
    request = demo.urllib.request.Request("https://api.sr.se/feed")
    result = demo._FeedRedirect().redirect_request(
        request, None, 301, "", {}, "https://public-api.sr.se/feed"
    )
    assert result.full_url == "https://public-api.sr.se/feed"


@pytest.mark.parametrize("body", [b"<!DOCTYPE rss>", b"X" * 101])
def test_bad_or_large_responses_are_rejected(monkeypatch, body):
    monkeypatch.setattr(demo, "MAX_BYTES", 100)
    opener = Mock()
    opener.open.return_value = io.BytesIO(body)
    monkeypatch.setattr(demo.urllib.request, "build_opener", lambda handler: opener)
    with pytest.raises(ValueError, match="Unexpected RSS"):
        demo._download("https://api.sr.se/rss")


def test_show_handles_missing_artwork_and_invalid_dates(monkeypatch):
    body = rss().replace(b"Sun, 20 Dec 2026 09:00:00 GMT", b"no date")
    body = body.replace(b"https://audio.example.org/1.mp3", b"javascript:alert(1)")
    body = body.replace(b"episode-2", b"episode-0")
    item = chart_item(3)
    item.artworkUrl = "https://other.example.org/cover.png"
    opener = Mock()
    opener.open.return_value = io.BytesIO(body)
    monkeypatch.setattr(demo.urllib.request, "build_opener", lambda handler: opener)
    result = demo._show(item, set())
    assert result["params"]["art"] == ""
    assert len(result["params"]["episodes"]) == 1
    assert not result["params"]["episodes"][0]["date"]


def test_write_content_uses_json_front_matter(tmp_path, chart):
    shows = demo.collect_shows(tmp_path)
    (tmp_path / "content" / "demo").mkdir(parents=True)
    demo.write_content(tmp_path, shows)
    files = sorted((tmp_path / "content" / "demo").glob("*.md"))
    assert len(files) == 20
    assert json.loads(files[0].read_text()) == shows["roster-1-1"]
    assert json.loads((tmp_path / "data" / "chart.json").read_text())["updated"].endswith("Z")


@pytest.mark.parametrize(
    "shows",
    [
        {},
        {f"pod-{n}": {} for n in range(21)},
        {"../elsewhere": {}},
        {"pod": {"params": {"episodes": []}}},
        {"pod": {"params": {"episodes": [1, 2, 3, 4]}}},
    ],
)
def test_write_content_rejects_bad_input(tmp_path, shows):
    with pytest.raises(ValueError):
        demo.write_content(tmp_path, shows)


def test_duplicate_audio_and_missing_metadata(monkeypatch):
    body = rss().replace(b"1.mp3", b"0.mp3")
    monkeypatch.setattr(demo, "_download", lambda url: body)
    item = chart_item(1)
    item.artistName = ""
    result = demo._show(item, set())
    assert len(result["params"]["episodes"]) == 2
    assert result["description"].startswith("Lyssna på Röster 1.")
    item.name = "<p></p>"
    assert demo._show(item, set()) is None


@pytest.mark.parametrize(
    "values, expected",
    [
        (["300", "20:00", "1:05:00"], 30),
        (["0:03", "", "N/A"], 1),
        (["01:30", "2:30", "0:00"], 2),
        (["", "0", "99999999", "2:69", "10 minutes"], None),
        ([], None),
    ],
)
def test_average_minutes_handles_rss_durations(values, expected):
    episodes = [{"duration": value} for value in values]
    assert demo._average_minutes(episodes) == expected


def test_genre_paths_handle_duplicate_names_empty_slugs_and_accents():
    names = ["Kör", "Kor", "!!!", "Kor", "Poddar"]
    shows = {str(n): {"params": {"genre": name}} for n, name in enumerate(names)}
    expected = {"kor": "Kor", "kor-2": "Kör", "poddar": "!!!", "poddar-2": "Poddar"}
    assert demo.genre_paths(shows) == expected
    assert demo.genre_paths(dict(reversed(shows.items()))) == expected
