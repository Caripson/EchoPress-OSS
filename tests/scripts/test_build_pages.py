import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts import build_pages as pages
from scripts.check_pages import _Document, check_pages

BASE = "https://example.org/Example-Project/"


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
    assert len(ET.parse(output / "sitemap.xml").findall(".//{*}loc")) == 7
    html = (output / "demo" / "sample-1" / "index.html").read_text()
    assert "https://example.org/Example-Project/demo/sample-1/" in html
    assert "<script>window.injected" not in html
    assert "A &lt;script" in html
    doc = _Document(output / "demo" / "sample-1" / "index.html")
    assert len(doc.tags["script"]) == 4
    assert len(doc.tags["source"]) == 1
    assert html.count("<audio") == 3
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
        ("demo/charts/index.html", "data-show", "data-gone", "chart count"),
        ("demo/index.html", "mosaic-logo", "removed", "mosaic"),
        ("demo/index.html", "podrin-index", "removed", "search index"),
        ("demo/index.html", "demo/assets/site.css", "style.css", "Podrin theme"),
        ("demo/sample-1/index.html", "fp-cover", "removed", "player controls"),
        ("demo/sample-1/index.html", "data-image", "removed", "player controls"),
        ("demo/sample-1/index.html", "row-play", "removed", "Episode count"),
        ("demo/sample-1/index.html", "preload=none", "preload=auto", "Episode count"),
        ("demo/genres/index.html", '"numberOfItems":1', '"numberOfItems":0', "listing"),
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
    pod = _Document(output / "demo/sample-1/index.html")
    player = next(img for img in pod.tags["img"] if img.get("class") == "player-cover")
    assert player["src"] == original.replace(".png", ".webp")
    assert any(
        img.get("fetchpriority") == "high" and img.get("src") == player["src"]
        for img in pod.tags["img"]
    )
    demo = _Document(output / "demo/index.html")
    tile = next(img for img in demo.tags["img"] if img.get("data-original") == original)
    for size in (200, 320, 400):
        assert f"/{size}x{size}bb.webp {size}w" in tile["srcset"]
    assert "50vw" in tile["sizes"]
    assert any(
        tag.get("property") == "og:image" and tag["content"] == original for tag in pod.tags["meta"]
    )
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


def test_demo_uses_original_podrin_theme_and_independent_preview(rendered, source):
    for path in pages.PODRIN_STATIC:
        original = source / "site" / "static" / path
        assert (rendered / "demo/assets" / original.name).read_bytes() == original.read_bytes()
    for path, preview in [("", "social.jpg"), ("sv", "social.jpg"), ("demo", "podrin.jpg")]:
        doc = _Document(rendered / path / "index.html")
        assert any(
            tag.get("property") == "og:image" and tag["content"] == BASE + "images/" + preview
            for tag in doc.tags["meta"]
        )


def test_theme_rejects_symlink_before_publishing(source, shows):
    js = source / "site/static/js/site.js"
    js.unlink()
    js.symlink_to(source / "site/static/logo.svg")
    with pytest.raises(ValueError, match="symlink in Podrin theme"):
        pages.build_pages(BASE, shows, root=source)
    assert not (source / "build/pages").exists()


def test_guide_shows_themes_author_and_real_translation_labels(rendered, source):
    import tomllib

    for language, selected in (("", "us"), ("sv", "se")):
        path = rendered / language / "index.html"
        doc = _Document(path)
        html = path.read_text("utf-8")
        assert doc.schema[0]["author"]["name"] == "Johan Caripson"
        assert any(tag.get("rel") == "author" for tag in doc.tags["a"])
        assert "make multisite-preview THEME=paper" in html
        assert "SQLite" in html and "data/archive/" in html
        assert {tag.get("id") for tag in doc.tags["section"]} >= {
            "themes",
            "languages",
            "how",
            "tips",
            "start",
        }
        shots = {
            link["data-device"]: link["href"] for link in doc.tags["a"] if "data-device" in link
        }
        assert set(shots) == {"iMac", "iPad", "iPhone"}
        for device, url in shots.items():
            assert url.endswith(f"/images/podrin-{device.lower()}.webp")
        controls = [i for i in doc.tags["input"] if i.get("name") == "market"]
        assert [i["value"] for i in controls if "checked" in i] == [selected]
        assert [i["value"] for i in controls] == list(pages.MARKETS)
        for key in pages.MARKETS:
            data = tomllib.loads((source / f"site/i18n/{key}.toml").read_text("utf-8"))
            assert data["mosaic_title"]["other"] in html
            assert f"site/public/{key}/" in html and f"_index.{key}.md" in html


def test_guide_does_not_publish_site_settings(source, shows):
    config = source / "site/hugo.toml"
    config.write_text(config.read_text().replace("se.example.org", "private.example.org"))
    output = pages.build_pages(BASE, shows, root=source)
    for page in [output / "index.html", output / "sv/index.html"]:
        assert "private.example.org" not in page.read_text()
    foreign = source / "site/i18n/fi.toml"
    foreign.unlink()
    foreign.symlink_to(config)
    with pytest.raises(ValueError, match="symlink"):
        pages.build_pages(BASE, shows, root=source)
