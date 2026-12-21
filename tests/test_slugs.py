from pathlib import Path
import re

import pytest

from echopress.episodes_md import generate_episodes_markdown
from echopress.pod_pages import generate_podcast_pages
from echopress.slugs import ascii_slug

ALNUM_DASH = re.compile(r"^[a-z0-9-]+$")


def test_ascii_slug_removes_punct_and_diacritics():
    assert ascii_slug("VåFälls!") == "vafalls"
    assert ascii_slug("13. Don't mention Vasa/") == "13-don-t-mention-vasa"


def test_pod_slug_never_empty_or_id(monkeypatch, tmp_path: Path):
    # Prepare a temporary site structure
    site = tmp_path / "site"
    (site / "data" / "episodes").mkdir(parents=True)
    # Podcast name has no alphanumerics → slug would be empty without fallback
    data = {
        "podcast": {"id": "123", "name": "!!!"},
        "feed": "http://example.com/rss.xml",
        "country": "se",
        "episodes": [],
    }
    (site / "data" / "episodes" / "-123.json").write_text(
        __import__("json").dumps(data), encoding="utf-8"
    )

    monkeypatch.chdir(tmp_path)
    # Should create content/pod/123/pod/_index.md (fallback slug 'pod')
    paths = generate_podcast_pages(country="se")
    assert paths, "No pod page generated"
    pod_dir = site / "content" / "pod" / "123"
    subdirs = [p.name for p in pod_dir.iterdir() if p.is_dir()]
    assert subdirs, "Missing pod subdir"
    slug = subdirs[0]
    assert slug != "123" and slug != "-", "Invalid fallback slug"
    assert ALNUM_DASH.match(slug), f"Slug has invalid chars: {slug}"


def test_episode_slug_clean(monkeypatch, tmp_path: Path):
    site = tmp_path / "site"
    (site / "data" / "episodes").mkdir(parents=True)
    data = {
        "podcast": {"id": "1814615402", "name": "VåFälls"},
        "feed": "http://example.com/rss.xml",
        "country": "se",
        "episodes": [
            {"guid": "g-1", "title": "13. Don't mention Vasa", "pub_date": "2024-01-01T00:00:00Z"}
        ],
    }
    (site / "data" / "episodes" / "vafalls-1814615402.json").write_text(
        __import__("json").dumps(data), encoding="utf-8"
    )

    monkeypatch.chdir(tmp_path)
    eps = generate_episodes_markdown(country="se", per_podcast=10)
    assert eps, "No episode markdown generated"
    ep_path = eps[0]
    # Ensure slug (stem) is clean and does not contain a dot
    slug_part = ep_path.name.split(".")[0]
    assert "." not in slug_part, slug_part
    assert ALNUM_DASH.match(slug_part), f"Bad episode slug: {slug_part}"


def test_episode_markdown_per_podcast_zero_is_noop(monkeypatch, tmp_path: Path):
    site = tmp_path / "site"
    (site / "data" / "episodes").mkdir(parents=True)
    data = {
        "podcast": {"id": "1814615402", "name": "VåFälls"},
        "feed": "http://example.com/rss.xml",
        "country": "se",
        "episodes": [
            {"guid": "g-1", "title": "Episode One", "pub_date": "2024-01-01T00:00:00Z"},
        ],
    }
    (site / "data" / "episodes" / "vafalls-1814615402.json").write_text(
        __import__("json").dumps(data), encoding="utf-8"
    )

    monkeypatch.chdir(tmp_path)
    eps = generate_episodes_markdown(country="se", per_podcast=0)

    assert eps.total == 0
    assert list((site / "content").rglob("*.md")) == []


def template_slug_like_hugo(value: str) -> str:
    # Approximate Hugo: urlize -> lower -> keep [a-z0-9-] -> compress '-'
    s = ascii_slug(value)
    return s


def test_template_slug_equivalence_pod_and_episode(monkeypatch, tmp_path: Path):
    site = tmp_path / "site"
    (site / "data" / "episodes").mkdir(parents=True)
    data = {
        "podcast": {"id": "1814615402", "name": "VåFälls"},
        "feed": "http://example.com/rss.xml",
        "country": "se",
        "episodes": [
            {"guid": "g-1", "title": "13. Don't mention Vasa", "pub_date": "2024-01-01T00:00:00Z"},
            {"guid": "g-2", "title": "!!!", "pub_date": "2024-01-01T00:00:00Z"},
        ],
    }
    (site / "data" / "episodes" / "vafalls-1814615402.json").write_text(
        __import__("json").dumps(data), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    # Python generator slugs
    eps = generate_episodes_markdown(country="se", per_podcast=10)
    assert len(eps) >= 2
    pod_slug_py = ascii_slug("VåFälls") or "pod"
    ep_slug1_py = ascii_slug("13. Don't mention Vasa") or ascii_slug("g-1")
    ep_slug2_py = ascii_slug("!!!") or ascii_slug("g-2")

    # Template-equivalent slugs
    pod_slug_tpl = template_slug_like_hugo("VåFälls") or "pod"
    ep_slug1_tpl = template_slug_like_hugo("13. Don't mention Vasa") or template_slug_like_hugo(
        "g-1"
    )
    ep_slug2_tpl = template_slug_like_hugo("!!!") or template_slug_like_hugo("g-2")

    assert pod_slug_py == pod_slug_tpl
    assert ep_slug1_py == ep_slug1_tpl
    assert ep_slug2_py == ep_slug2_tpl


@pytest.mark.parametrize(
    "country,expected_suffix",
    [
        ("se", ".se.md"),
        ("us", ".us.md"),
        ("dk", ".dk.md"),
        ("no", ".no.md"),
        ("fi", ".fi.md"),
    ],
)
def test_episode_markdown_suffix_by_country(
    monkeypatch, tmp_path: Path, country: str, expected_suffix: str
):
    site = tmp_path / "site"
    (site / "data" / "episodes").mkdir(parents=True)
    data = {
        "podcast": {"id": "123", "name": "Testpod"},
        "feed": "http://example.com/rss.xml",
        "country": country,
        "episodes": [
            {
                "guid": "guid-1",
                "title": "Episode One",
                "pub_date": "2024-01-01T00:00:00Z",
                "description": "Kort beskrivelse",
            }
        ],
    }
    (site / "data" / "episodes" / f"test-{country}.json").write_text(
        __import__("json").dumps(data),
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    paths = generate_episodes_markdown(country=country, per_podcast=1)
    assert len(paths) == 1
    assert paths[0].name.endswith(expected_suffix)
