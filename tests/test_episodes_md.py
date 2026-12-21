import json

from echopress.episodes_md import generate_episodes_markdown


def test_episode_description_is_text_and_cannot_insert_a_shortcode(monkeypatch, tmp_path):
    source = tmp_path / "site" / "data" / "episodes"
    source.mkdir(parents=True)
    episode = {
        "title": "Sample",
        "pub_date": "2026-01-01",
        "description": (
            "<p>Example &amp; text</p><br> {{% unexpected %}} "
            "&lt;tag&gt; [link](https://example.org)"
        ),
    }
    data = {"podcast": {"name": "Show", "id": "456"}, "episodes": [episode]}
    (source / "show.json").write_text(json.dumps(data))
    monkeypatch.chdir(tmp_path)
    [result] = generate_episodes_markdown()
    content = result.read_text()
    assert "Example &amp; text" in content
    assert "&lt;tag&gt;" in content
    assert "{{" not in content and "<p>" not in content and "[link]" not in content
