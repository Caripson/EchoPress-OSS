import json
from pathlib import Path

from echopress.markdown_gen import generate_markdown


def test_generate_markdown_creates_files(tmp_path: Path, monkeypatch):
    processed = tmp_path / "processed"
    processed.mkdir()
    site = tmp_path / "site"
    posts_dir = site / "content" / "posts"
    posts_dir.mkdir(parents=True)

    data = {
        "slug": "sample-episode",
        "date": "2024-01-02T03:04:05Z",
        "review": "Neutral, factual review text.",
        "takeaways": ["Point A", "Point B"],
        "quotes": [
            {"text": "A memorable line.", "timestamp": "00:10:00"},
            {"text": "Another quote."},
        ],
        "tags": ["podcast", "ai"],
        "seo_title": "AI and Podcasts",
        "meta_description": "A short meta description.",
        "transcript_excerpt": "Lorem ipsum dolor sit amet.",
    }
    (processed / "sample-episode.json").write_text(json.dumps(data), encoding="utf-8")

    paths = generate_markdown(processed_dir=processed, posts_dir=posts_dir)
    assert len(paths) == 1
    md = paths[0]
    assert md.exists()
    content = md.read_text(encoding="utf-8")
    assert "title:" in content and "AI and Podcasts" in content
    assert "## Key Takeaways" in content
    assert "## Quotes" in content
