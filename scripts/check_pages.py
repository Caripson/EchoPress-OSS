"""Check the exact HTML, links and sitemap to be uploaded to GitHub Pages."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from echopress.demo import EPISODE_LIMIT, SHOW_LIMIT


class _Document(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.tags: dict[str, list[dict]] = {}
        self.schema = []
        self.title = ""
        self._text = ""
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.tags.setdefault(tag, []).append(values)
        if tag == "title" or (tag == "script" and values.get("type") == "application/ld+json"):
            self._text = tag

    def handle_data(self, data):
        if self._text == "script":
            self.schema.append(json.loads(data))
        if self._text == "title":
            self.title += data

    def handle_endtag(self, tag):
        if tag == self._text:
            self._text = ""

    def links(self):
        for tag, attr in (("a", "href"), ("link", "href"), ("img", "src"), ("script", "src")):
            for values in self.tags.get(tag, []):
                if attr in values:
                    yield values[attr]
        for image in self.tags.get("img", []):
            for source in image.get("srcset", "").split(","):
                if source.strip():
                    yield source.strip().split()[0]
        for tag in self.tags.get("meta", []):
            if tag.get("property") == "og:image" and tag.get("content"):
                yield tag["content"]


def _check_links(doc: _Document, url: str, root: Path, base_url: str) -> None:
    for link in doc.links():
        address = urljoin(url, link)
        parts = urlsplit(address)
        if parts.netloc != urlsplit(base_url).netloc:
            if parts.scheme != "https":
                raise ValueError(f"Insecure external link on {url}")
            continue
        if not address.startswith(base_url):
            raise ValueError(f"Link outside Pages site on {url}")
        path = unquote(parts.path[len(urlsplit(base_url).path) :])
        resource = root / path
        if resource.is_dir():
            resource /= "index.html"
        if not resource.is_file():
            raise ValueError(f"Missing resource {path} on {url}")


def check_pages(root: Path, base_url: str, shows: dict[str, dict]) -> None:
    """Reject missing, stale or oversized pages before the deploy job runs."""
    if not 1 <= len(shows) <= SHOW_LIMIT:
        raise ValueError("Unexpected show count")
    expected = {"", "sv/", "demo/"} | {f"demo/{slug}/" for slug in shows}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*.html")}
    if actual != {"404.html"} | {path + "index.html" for path in expected}:
        raise ValueError("Unexpected or missing HTML in Pages artifact")
    # Only website assets can accompany the validated HTML. Exclude archives,
    # credentials and exports even if a local copy ends up under pages/static/.
    assets = {"site.js", "style.css", "sitemap.xml", "robots.txt"}
    for resource in root.rglob("*"):
        path = resource.relative_to(root)
        if resource.is_symlink():
            raise ValueError("Unexpected symlink in Pages artifact")
        if resource.is_dir() or path.as_posix() in actual | assets:
            continue
        if path.parent == Path("images") and path.suffix in {".webp", ".svg", ".jpg"}:
            continue
        if path.parent == Path("fonts") and (path.suffix == ".woff2" or path.match("*-OFL.txt")):
            continue
        raise ValueError("Unexpected data or media in Pages artifact")
    sitemap = ElementTree.parse(root / "sitemap.xml")
    urls = [loc.text for loc in sitemap.findall(".//{*}loc")]
    if sorted(urls) != sorted(base_url + path for path in expected):
        raise ValueError("Sitemap does not match the published pages")
    if f"Sitemap: {base_url}sitemap.xml" not in (root / "robots.txt").read_text():
        raise ValueError("Missing sitemap reference")

    titles = set()
    for path in sorted(expected):
        url = base_url + path
        doc = _Document(root / path / "index.html")
        tags = doc.tags
        meta = {m.get("property", m.get("name")): m.get("content") for m in tags["meta"]}
        canonical = [link["href"] for link in tags["link"] if link.get("rel") == "canonical"]
        if (
            canonical != [url]
            or meta.get("og:url") != url
            or not meta.get("description")
            or not meta.get("og:image")
            or "noindex" in meta.get("robots", "")
            or len(tags.get("h1", [])) != 1
            or not doc.title
            or doc.title in titles
            or len(doc.schema) != 1
            or doc.schema[0].get("url") != url
        ):
            raise ValueError(f"Invalid metadata or headings on {url}")
        titles.add(doc.title)
        _check_links(doc, url, root, base_url)
        if path in {"", "sv/"}:
            languages = {
                link.get("hreflang"): link.get("href")
                for link in tags["link"]
                if link.get("rel") == "alternate"
            }
            if languages != {"en": base_url, "sv": base_url + "sv/", "x-default": base_url}:
                raise ValueError("Missing or incorrect language links")
        if path == "demo/":
            listed = [li for li in tags["li"] if "data-show" in li]
            if len(listed) != len(shows):
                raise ValueError("Demo chart count mismatch")
        if path.startswith("demo/") and path != "demo/":
            slug = path.split("/")[1]
            episodes = shows[slug]["params"]["episodes"]
            media = [audio.get("src") for audio in tags.get("audio", [])]
            if (
                not 1 <= len(media) <= EPISODE_LIMIT
                or media != [episode["audio"] for episode in episodes]
                or len(doc.schema[0].get("episode", [])) != len(episodes)
            ):
                raise ValueError(f"Episode count or audio mismatch on {url}")
