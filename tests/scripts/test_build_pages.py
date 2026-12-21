import os
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts import build_pages as pages
from scripts.check_pages import _Document, check_pages

BASE = "https://example.org/Example-Project/"


@pytest.fixture
def shows():
    return {
        "sample-1": {
            "title": "Röster & ljud",
            "weight": 1,
            "description": "Sökbara avsnitt i en poddkatalog.",
            "params": {
                "lang": "sv",
                "artist": "Example Studio",
                "genre": "Historia",
                "art": "",
                "apple": "https://podcasts.apple.com/se/podcast/id1",
                "intro": "Röster om en plats.",
                "episodes": [
                    {
                        "title": "A <script> & B",
                        "audio": "https://audio.example.org/a.mp3?a=1&b=2",
                        "date": "2026-03-03T11:00:00Z",
                        "duration": "14:00",
                        "summary": "</script><script>window.injected=true</script>",
                    },
                    {
                        "title": "Andra avsnittet",
                        "audio": "https://audio.example.org/b.mp3",
                        "date": "",
                        "duration": "",
                        "summary": "",
                    },
                ],
            },
        }
    }


@pytest.fixture
def source(tmp_path):
    if not shutil.which(os.getenv("HUGO", "hugo")):
        pytest.skip("Install Hugo to run the Pages integration tests")
    shutil.copytree(pages.ROOT / "pages", tmp_path / "pages")
    return tmp_path


@pytest.fixture
def rendered(source, shows):
    return pages.build_pages(BASE, shows, root=source)


def test_entire_site_under_subpath(source, shows):
    previous = source / "build" / "pages" / "demo" / "stale"
    previous.mkdir(parents=True)
    (previous / "index.html").write_text("stale")
    private = source / "site" / "static" / "api"
    private.mkdir(parents=True)
    (private / "episodes.json").write_text("private")
    output = pages.build_pages(BASE.rstrip("/"), shows, root=source)
    assert not previous.exists()
    assert not list(output.rglob("*.json"))
    assert (private / "episodes.json").is_file()
    assert len(ET.parse(output / "sitemap.xml").findall(".//{*}loc")) == 4
    html = (output / "demo" / "sample-1" / "index.html").read_text()
    assert "https://example.org/Example-Project/demo/sample-1/" in html
    assert "<script>window.injected" not in html
    assert "<h3>A &lt;script" in html
    assert len(_Document(output / "demo" / "sample-1" / "index.html").tags["script"]) == 2
    assert html.count("<audio") == 2
    assert html.count("datePublished") == 1
    assert "noindex" in (output / "404.html").read_text()
    for path in ["", "sv"]:
        home = (output / path / "index.html").read_text()
        assert "hreflang=" in home
        assert '"/Example-Project/' in home or "=/Example-Project/" in home
        assert "SoftwareSourceCode" in home


def test_bad_generation_preserves_previous_artifact(rendered, source):
    content = (rendered / "index.html").read_bytes()
    with pytest.raises(ValueError):
        pages.build_pages(BASE, {}, root=source)
    assert (rendered / "index.html").read_bytes() == content


def test_output_symlink_is_never_replaced(source, shows):
    target = source / "build" / "pages"
    target.parent.mkdir()
    target.symlink_to(source)
    with pytest.raises(ValueError, match="symlink"):
        pages.build_pages(BASE, shows, root=source)
    assert target.is_symlink()


@pytest.mark.parametrize("base", ["ftp://host.net", "https://u@host.org", "https://a.org?a=b", ""])
def test_invalid_base_url(base, shows):
    with pytest.raises(ValueError, match="base URL"):
        pages.build_pages(base, shows)


@pytest.mark.parametrize(
    "file,needle,replacement,reason",
    [
        ("index.html", "href=/Example-Project/style.css", "href=/missing.css", "outside Pages"),
        ("index.html", "style.css", "missing.css", "Missing resource"),
        ("index.html", "echopress_hu_", "absent_hu_", "Missing resource"),
        ("sv/index.html", "x-default", "x-removed", "language links"),
        ("sv/index.html", "https://example.org/", "http://example.org/", "metadata"),
        ("demo/index.html", "data-show", "data-gone", "chart count"),
        ("index.html", "https://github.com/", "http://github.com/", "Insecure external"),
        ("demo/sample-1/index.html", "<audio", "<removed", "Episode count"),
        ("sitemap.xml", "sample-1", "extra", "Sitemap"),
        ("robots.txt", "sitemap.xml", "missing.xml", "sitemap reference"),
    ],
)
def test_invalid_html_never_deploys(rendered, shows, file, needle, replacement, reason):
    path = rendered / file
    text = path.read_text()
    if needle.startswith("href=") and needle not in text:
        needle = 'href="/Example-Project/style.css"'
    assert needle in text
    path.write_text(text.replace(needle, replacement))
    with pytest.raises(ValueError, match=reason):
        check_pages(rendered, BASE, shows)


@pytest.mark.parametrize("extension", ["html", "mp3", "json", "env", "sqlite", "zip"])
def test_stale_content_is_not_publishable(rendered, shows, extension):
    (rendered / f"stale.{extension}").touch()
    with pytest.raises(ValueError, match="Unexpected"):
        check_pages(rendered, BASE, shows)


def test_command_uses_isolated_inputs(monkeypatch, source, shows, capsys):
    monkeypatch.setattr(pages, "ROOT", source)
    monkeypatch.setattr(pages, "collect_shows", lambda _: shows)
    build = pages.build_pages
    monkeypatch.setattr(pages, "build_pages", lambda url, data: build(url, data, root=source))
    monkeypatch.setattr(sys, "argv", ["build_pages", "--base-url", BASE])
    pages.main()
    assert "Verified 1 podcasts and 2 episodes" in capsys.readouterr().out
    with pytest.raises(ValueError, match="show count"):
        check_pages(Path("unused"), BASE, {})


def test_image_variants_keep_original_and_have_local_fallback(source, shows):
    original = "https://is1-ssl.mzstatic.com/image/thumb/show/600x600bb.png"
    shows["sample-1"]["params"]["art"] = original
    output = pages.build_pages(BASE, shows, root=source)
    doc = _Document(output / "index.html")
    cover = next(img for img in doc.tags["img"] if img.get("class") == "cover")
    assert cover["src"].endswith("/400x400bb.webp")
    assert cover["data-original"] == original
    assert cover["data-fallback"] == "/Example-Project/images/mark.svg"
    hero = next(img for img in doc.tags["img"] if img.get("class") == "illustration")
    assert "768w" in hero["srcset"] and "1536w" in hero["srcset"]
    csp = next(t for t in doc.tags["meta"] if t.get("http-equiv") == "Content-Security-Policy")
    assert "connect-src 'self'" in csp["content"]


def test_output_rejects_linked_assets(rendered, shows):
    (rendered / "images" / "link.jpg").symlink_to(rendered / "images" / "social.jpg")
    with pytest.raises(ValueError, match="symlink"):
        check_pages(rendered, BASE, shows)
