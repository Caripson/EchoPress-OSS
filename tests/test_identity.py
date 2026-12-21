from echopress.identity import (
    feed_hash_for_url,
    normalize_feed_url,
    podcast_uid_for_feed_url,
    shard_for_id,
)


def test_normalize_feed_url_is_conservative():
    assert (
        normalize_feed_url(" HTTPS://Example.COM:443/Path/Feed.xml?A=1#frag ")
        == "https://example.com/Path/Feed.xml?A=1"
    )
    assert normalize_feed_url("http://Example.COM:80/RSS") == "http://example.com/RSS"
    assert normalize_feed_url("https://Example.COM:8443/RSS") == "https://example.com:8443/RSS"


def test_normalize_feed_url_does_not_merge_query_path_case_or_trailing_slash():
    base = "https://example.com/Feed"
    assert normalize_feed_url(f"{base}?a=1") != normalize_feed_url(f"{base}?a=2")
    assert normalize_feed_url("https://example.com/Feed") != normalize_feed_url(
        "https://example.com/feed"
    )
    assert normalize_feed_url("https://example.com/feed") != normalize_feed_url(
        "https://example.com/feed/"
    )


def test_same_normalized_feed_url_has_same_uid():
    a = "HTTPS://Example.COM:443/Path/rss.xml#x"
    b = "https://example.com/Path/rss.xml"
    assert feed_hash_for_url(a) == feed_hash_for_url(b)
    assert podcast_uid_for_feed_url(a) == podcast_uid_for_feed_url(b)


def test_shard_for_id():
    assert shard_for_id("ABCDEF") == "ab"
    assert shard_for_id("a") == "a_"
    assert shard_for_id("") == "__"
