from pathlib import Path

from echopress.utils import safe_write


def test_safe_write_skips_identical_content(tmp_path: Path):
    target = tmp_path / "sample.md"

    assert safe_write(target, "hello world\n")
    first_mtime = target.stat().st_mtime_ns

    assert not safe_write(target, "hello world\n")
    assert target.stat().st_mtime_ns == first_mtime

    assert safe_write(target, "hello universe\n")
    assert target.read_text(encoding="utf-8") == "hello universe\n"


def test_plain_text_handles_publisher_markup():
    from echopress.utils import plain_text

    assert plain_text("<p>A &amp; B</p><p>C</p>") == "A & B C"
    assert plain_text(None) == ""
    assert plain_text("<b>Broken") == "Broken"
