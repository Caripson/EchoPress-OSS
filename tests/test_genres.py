import json
from pathlib import Path

from echopress.genres import generate_genre_pages


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_generate_genre_pages_can_scope_to_selected_genres(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_json(
        tmp_path / "site" / "data" / "charts" / "se.json",
        {
            "country": "se",
            "podcasts": [
                {"id": "1", "name": "One", "genres": ["Nyheter", "Sport"]},
            ],
        },
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "genres" / "se" / "nyheter.json",
        {"country": "se", "genre": "Nyheter", "podcasts": []},
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "genres" / "se" / "sport.json",
        {"country": "se", "genre": "Sport", "podcasts": []},
    )

    written = generate_genre_pages(country="se", genres=["nyheter"])

    assert written == [tmp_path / "site" / "content" / "genres" / "nyheter" / "_index.se.md"]
    assert (tmp_path / "site" / "content" / "genres" / "_index.se.md").exists()
    assert (tmp_path / "site" / "content" / "genres" / "nyheter" / "_index.se.md").exists()
    assert not (tmp_path / "site" / "content" / "genres" / "sport" / "_index.se.md").exists()


def test_generate_genre_pages_writes_nested_subgenre_pages(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_json(
        tmp_path / "site" / "data" / "charts" / "se.json",
        {"country": "se", "podcasts": []},
    )
    _write_json(
        tmp_path / "site" / "data" / "charts" / "subgenres" / "se" / "nyheter" / "politik.json",
        {
            "country": "se",
            "category_type": "subgenre",
            "category_path": "nyheter/politik",
            "genre": "Nyheter",
            "genre_slug": "nyheter",
            "subgenre": "Politik",
            "subgenre_slug": "politik",
            "seo_indexable": False,
            "podcasts": [{"id": "1", "name": "One"}],
        },
    )

    written = generate_genre_pages(
        country="se",
        genres=[],
        subgenres=["nyheter/politik"],
    )
    path = tmp_path / "site" / "content" / "genres" / "nyheter" / "politik" / "_index.se.md"
    text = path.read_text(encoding="utf-8")

    assert written == [path]
    assert "category_type: subgenre" in text
    assert "subgenre_key: 'Politik'" in text
    assert "robots: 'noindex,follow'" in text
