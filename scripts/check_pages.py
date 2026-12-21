"""Check the exact HTML, links and sitemap to be uploaded to GitHub Pages."""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from echopress.demo import EPISODE_LIMIT, SHOW_LIMIT, genre_paths


class _Document(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.tags: dict[str, list[dict]] = {}
        self.schema = []
        self.search_index = []
        self.title = ""
        self._text = ""
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.tags.setdefault(tag, []).append(values)
        if tag == "title" or (tag == "script" and values.get("type") == "application/ld+json"):
            self._text = tag
        elif tag == "script" and values.get("id") == "podrin-index":
            self._text = "index"

    def handle_data(self, data):
        if self._text == "script":
            self.schema.append(json.loads(data))
        if self._text == "index":
            self.search_index = json.loads(data)
        if self._text == "title":
            self.title += data

    def handle_endtag(self, tag):
        if tag == self._text or (tag == "script" and self._text == "index"):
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


def _check_player(doc: _Document, show: dict, url: str) -> None:
    episodes = show["params"]["episodes"]
    tags = doc.tags
    ids = {tag["id"] for group in tags.values() for tag in group if "id" in tag}
    controls = {
        "ep-player",
        "full-player",
        "open-full-player",
        "fp-cover",
        "fp-title",
        "fp-play",
        "fp-bar",
        "fp-speed",
        "fp-back",
        "fp-fwd",
    }
    covers = [img.get("src") for img in tags.get("img", []) if img.get("class") == "player-cover"]
    buttons = [b for b in tags.get("button", []) if "row-play" in b.get("class", "").split()]
    audio = tags.get("audio", [])
    sources = [item["audio"] for item in episodes]
    schema = doc.schema[0].get("episode", [])
    if (
        not 1 <= len(episodes) <= EPISODE_LIMIT
        or [b.get("data-audio") for b in buttons] != sources
        or [b.get("data-title") for b in buttons] != [ep["title"] for ep in episodes]
        or [item.get("src") for item in tags.get("source", [])] != sources[:1]
        or [item.get("src") for item in audio if "controls" in item] != sources
        or len(audio) != len(sources) + 1
        or any(item.get("preload") != "none" or "autoplay" in item for item in audio)
        or [ep.get("associatedMedia", {}).get("contentUrl") for ep in schema] != sources
    ):
        raise ValueError(f"Episode count or audio mismatch on {url}")
    if (
        not controls <= ids
        or len(covers) != 1
        or not covers[0]
        or any(b.get("data-image") != covers[0] for b in buttons)
    ):
        raise ValueError(f"Missing Podrin player controls or artwork on {url}")


def _check_demo(doc: _Document, path: str, base_url: str, shows: dict, genres: dict) -> None:
    expected = {base_url + f"demo/{slug}/" for slug in shows}
    urls = [urljoin(base_url, row["url"]) for row in doc.search_index]
    if len(urls) != len(shows) or set(urls) != expected:
        raise ValueError("Invalid Podrin search index")
    resources = {urljoin(base_url, link) for link in doc.links()}
    for asset in ("site.js", "site.css", "logo.svg"):
        if base_url + "demo/assets/" + asset not in resources:
            raise ValueError("Missing Podrin theme")
    slug = path.split("/")[1]
    if slug in shows:
        _check_player(doc, shows[slug], base_url + path)
        return
    if path == "demo/":
        ranked = sorted(shows, key=lambda key: shows[key]["weight"])
        expected = {base_url + f"demo/{key}/" for key in ranked[:12]}
        if not any(t.get("class") == "mosaic-logo" for t in doc.tags.get("svg", [])):
            raise ValueError("Missing Podrin mosaic")
    elif path == "demo/charts/":
        listed = [li for li in doc.tags.get("li", []) if "data-show" in li]
        if len(listed) != len(shows):
            raise ValueError("Demo chart count mismatch")
    elif path == "demo/genres/":
        expected = {base_url + f"demo/genres/{key}/" for key in genres}
    else:
        genre = genres[path.split("/")[2]]
        expected = {
            base_url + f"demo/{key}/"
            for key, show in shows.items()
            if show["params"]["genre"] == genre
        }
    listing = doc.schema[0].get("mainEntity", {})
    listed_urls = [entry["item"]["url"] for entry in listing.get("itemListElement", [])]
    if (
        set(listed_urls) != expected
        or len(listed_urls) != len(expected)
        or listing.get("numberOfItems") != len(expected)
        or not expected <= resources
    ):
        raise ValueError(f"Podrin listing or structured data mismatch on {path}")


def check_pages(root: Path, base_url: str, shows: dict[str, dict]) -> None:
    """Reject missing, stale or oversized pages before the deploy job runs."""
    if not 1 <= len(shows) <= SHOW_LIMIT:
        raise ValueError("Unexpected show count")
    genres = genre_paths(shows)
    expected = {"", "sv/", "demo/", "demo/charts/", "demo/genres/"}
    expected.update(f"demo/{slug}/" for slug in shows)
    expected.update(f"demo/genres/{key}/" for key in genres)
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*.html")}
    if actual != {"404.html"} | {path + "index.html" for path in expected}:
        raise ValueError("Unexpected or missing HTML in Pages artifact")
    # Only website assets can accompany the validated HTML. Exclude archives,
    # credentials and exports even if a local copy ends up under pages/static/.
    assets = {"site.js", "style.css", "sitemap.xml", "robots.txt"}
    assets.update(
        f"demo/assets/{name}"
        for name in ("site.css", "site.js", "demo.css", "logo.svg", "favicon.svg")
    )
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
        if path.startswith("demo/"):
            _check_demo(doc, path, base_url, shows, genres)
