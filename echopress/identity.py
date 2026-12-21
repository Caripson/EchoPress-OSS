from __future__ import annotations

import hashlib
import urllib.parse


def _split_host_port(host_port: str) -> tuple[str, str | None]:
    if host_port.startswith("["):
        end = host_port.find("]")
        if end >= 0:
            host = host_port[: end + 1]
            rest = host_port[end + 1 :]
            if rest.startswith(":") and rest[1:].isdigit():
                return host, rest[1:]
            return host, None
    if host_port.count(":") == 1:
        host, port = host_port.rsplit(":", 1)
        if port.isdigit():
            return host, port
    return host_port, None


def normalize_feed_url(url: str) -> str:
    """Conservative feed URL normalization.

    The identity rules are intentionally narrow: whitespace, scheme/host case,
    fragments, and default ports only. Query strings, path case, redirects, and
    trailing slashes are left untouched.
    """
    text = str(url or "").strip()
    if not text:
        return ""

    parts = urllib.parse.urlsplit(text)
    scheme = parts.scheme.lower()
    netloc = parts.netloc

    if netloc:
        userinfo = ""
        host_port = netloc
        if "@" in host_port:
            userinfo, host_port = host_port.rsplit("@", 1)
            userinfo += "@"
        host, port = _split_host_port(host_port)
        host = host.lower()
        default_port = (scheme == "http" and port == "80") or (scheme == "https" and port == "443")
        netloc = userinfo + host + (f":{port}" if port and not default_port else "")

    return urllib.parse.urlunsplit((scheme, netloc, parts.path, parts.query, ""))


def feed_hash_for_url(url: str) -> str:
    normalized = normalize_feed_url(url)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def podcast_uid_for_feed_url(url: str) -> str:
    return feed_hash_for_url(url)


def shard_for_id(value: str) -> str:
    text = str(value or "").strip().lower()
    if len(text) >= 2:
        return text[:2]
    if len(text) == 1:
        return f"{text}_"
    return "__"
