import json
from pathlib import Path

from echopress.identity import podcast_uid_for_feed_url
from echopress.pod_pages import generate_podcast_pages
from echopress.site_archive import site_slug_for_podcast


def test_podcast_page_generator_writes_api_hydration_metadata(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    feed = "https://example.com/feed.xml"
    pod = {"id": "123", "name": "Test Pod", "slug": "test-pod", "feedUrl": feed}
    data_dir = tmp_path / "site" / "data" / "episodes"
    data_dir.mkdir(parents=True)
    (data_dir / "test-pod-123.json").write_text(
        json.dumps({"country": "se", "feed": feed, "podcast": pod, "episodes": []}),
        encoding="utf-8",
    )

    paths = generate_podcast_pages("se")

    assert len(paths) == 1
    text = paths[0].read_text(encoding="utf-8")
    site_slug = site_slug_for_podcast(pod)
    assert f"site_slug: '{site_slug}'" in text
    assert f"podcast_uid: '{podcast_uid_for_feed_url(feed)}'" in text
    assert f"api_url: '/api/se/podcasts/{site_slug}/episodes.json'" in text


def test_podcast_page_generator_can_scope_to_selected_ids(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    data_dir = tmp_path / "site" / "data" / "episodes"
    data_dir.mkdir(parents=True)
    (data_dir / "one-1.json").write_text(
        json.dumps({"country": "se", "podcast": {"id": "1", "name": "One"}, "episodes": []}),
        encoding="utf-8",
    )
    (data_dir / "two-2.json").write_text(
        json.dumps({"country": "se", "podcast": {"id": "2", "name": "Two"}, "episodes": []}),
        encoding="utf-8",
    )

    paths = generate_podcast_pages("se", podcast_ids={"1"})

    assert len(paths) == 1
    assert (tmp_path / "site" / "content" / "pod" / "1").exists()
    assert not (tmp_path / "site" / "content" / "pod" / "2").exists()


def test_podcast_template_contains_progressive_hydration_hooks():
    root = Path(__file__).resolve().parents[1]
    text = (root / "site" / "layouts" / "pod" / "list.html").read_text(encoding="utf-8")
    assert "data-episodes-hydrate" in text
    assert "data-api-url" in text
    assert "data-site-slug" in text
    assert "data-podcast-uid" in text
    assert "/api/%s/podcasts/%s/episodes.json" in text


def test_podcast_hydration_js_fetches_site_api_and_avoids_inner_html():
    root = Path(__file__).resolve().parents[1]
    text = (root / "site" / "static" / "js" / "podcast-episodes.js").read_text(encoding="utf-8")
    assert "fetch(apiUrl" in text
    assert "cache: 'no-cache'" in text
    assert "data.version !== 1" in text
    assert "rss" not in text.lower()
    assert "innerHTML" not in text
    assert "createElement" in text
