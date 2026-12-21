import os
import shutil

import pytest

from scripts import build_pages as pages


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
    paths = ["hugo.toml", *(f"i18n/{key}.toml" for key in pages.MARKETS)]
    paths.extend(f"static/{name}" for name in pages.PODRIN_STATIC)
    paths.extend(f"layouts/partials/{name}.html" for name in pages.PODRIN_PARTIALS)
    for path in paths:
        target = tmp_path / "site" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pages.ROOT / "site" / path, target)
    return tmp_path
