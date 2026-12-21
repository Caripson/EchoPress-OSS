import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from echopress.locale import get_locale
from echopress.site_archive import site_membership
from scripts.check_pages import _Document
from scripts.multisite_example import COUNTRIES, INPUTS, ROOT, build_example
from scripts.prepare_hugo_preview import copy_path

LOCALES = {"se": "sv-SE", "us": "en-US", "dk": "da-DK", "no": "nb-NO", "fi": "fi-FI"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def checkout(tmp_path):
    for path in (*INPUTS, "themes/paper"):
        copy_path(ROOT / "site" / path, tmp_path / "site" / path)
    for path in ("data/sites", "examples/multisite"):
        copy_path(ROOT / path, tmp_path / path)
    return tmp_path


def test_five_sites_share_feeds_and_keep_separate_search_and_audio(checkout, monkeypatch):
    if not shutil.which(os.getenv("HUGO", "hugo")):
        pytest.skip("Install Hugo to build the multisite example")
    monkeypatch.setenv("HUGO_FAST", "1")
    private = checkout / "site/static/api/private.json"
    private.parent.mkdir(parents=True)
    private.write_text("local-only")
    output = build_example(root=checkout)
    assert not list(output.rglob("private.json"))
    assert private.read_text() == "local-only"

    uid_set = set()
    for number, country in enumerate(COUNTRIES, start=1):
        translations = tomllib.loads((checkout / f"site/i18n/{country}.toml").read_text("utf-8"))
        members = site_membership(country, root=output)
        assert len(members) == 2
        shared = next(member for member in members if member["apple_collection_id"] == "101")
        uid_set.add(shared["podcast_uid"])
        root = output / "site/public" / country
        homepage = _Document(root / "index.html")
        assert "mosaic-logo" in (root / "index.html").read_text("utf-8")
        assert homepage.tags["html"][0]["lang"] == LOCALES[country]
        assert homepage.schema[0]["inLanguage"] == LOCALES[country]
        assert homepage.schema[0]["name"] == homepage.title
        for path in ("index.html", "charts/index.html", "pod/101/radio-atlas/index.html"):
            doc = _Document(root / path)
            assert len(doc.tags["title"]) == 1
            assert len(doc.schema) == 1
            assert sorted(t["hreflang"] for t in doc.tags["link"] if "hreflang" in t) == sorted(
                LOCALES.values()
            )
        assert (root / "genres/index.html").exists()
        for name in ("index.json", "search-index.json"):
            index = read(root / name)
            assert index["country"] == country
            assert {p["id"] for p in index["podcasts"]} == {"101", str(200 + number)}
        assert {p.name for p in (root / "pod").iterdir() if p.name.isdigit()} == {
            "101",
            str(200 + number),
        }
        assert [p.name for p in (root / "api").iterdir()] == [country]
        api_path = f"api/{country}/podcasts/radio-atlas-101/episodes.json"
        api = read(root / api_path)
        assert api["site_key"] == country
        assert api["podcast_uid"] == shared["podcast_uid"]
        assert api["episodes"][0]["audio_url"] == "/example.wav"
        assert (root / "example.wav").read_bytes()[:4] == b"RIFF"

        show = root / "pod/101/radio-atlas/index.html"
        assert f"/{api_path}" in show.read_text("utf-8")
        assert _Document(show).schema[0]["@type"] == "PodcastSeries"
        assert translations["seek_back"]["other"] in show.read_text("utf-8")
        episode = root / "101/radio-atlas/episodes/radio-atlas-01/index.html"
        assert _Document(episode).schema[0]["@type"] == "PodcastEpisode"
        data = output / "site/data/episodes"
        local = [read(f) for f in data.glob("*atlas-101.json") if read(f)["country"] == country]
        assert len(local) == 1
        assert local[0]["podcast"]["genres"] == [get_locale(country).genre_name_map["News"]]

    assert len(uid_set) == 1
    uid = uid_set.pop()
    assert sorted(read(output / "data/indexes/global/podcast_sites.json")[uid]) == sorted(COUNTRIES)
    episodes = output / "data/archive/canonical/episodes" / uid[:2] / uid
    assert len((episodes / "episodes.jsonl").read_text().splitlines()) == 1
    assert len(list((output / "data/archive/canonical/podcasts").rglob("*.json"))) == 6
    assert (output / "site/public/us/pages/about/index.html").is_file()
    assert (output / "site/public/se/pages/om/index.html").is_file()

    # Changing the template should leave the player, languages and search intact.
    build_example("paper", root=checkout)
    for country in COUNTRIES:
        root = output / "site/public" / country
        assert "class=paper" in (root / "index.html").read_text("utf-8")
        assert list(root.glob("theme.min.*.css"))
        assert "ep-player" in (root / "pod/101/radio-atlas/index.html").read_text("utf-8")
        assert read(root / "search-index.json")["count"] == 2


def test_example_rejects_unrelated_output_and_unknown_theme(tmp_path):
    with pytest.raises(ValueError, match="Unknown local theme"):
        build_example("../site", root=tmp_path)
    output = tmp_path / "build/multisite-example"
    output.mkdir(parents=True)
    (output / "keep").touch()
    with pytest.raises(ValueError, match="unrelated"):
        build_example(root=tmp_path)
    assert (output / "keep").exists()


def test_failed_build_preserves_previous_example_and_working_directory(checkout, monkeypatch):
    target = checkout / "build/multisite-example"
    target.mkdir(parents=True)
    (target / ".echopress-multisite-example").touch()
    (target / "keep").touch()
    cwd = Path.cwd()

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        build_example(root=checkout)
    assert (target / "keep").exists()
    assert Path.cwd() == cwd
