from echopress.taxonomy import build_taxonomy_documents


def test_build_taxonomy_documents_translates_supported_sites():
    taxonomy, labels = build_taxonomy_documents(
        {
            "26": {
                "subgenres": {
                    "1489": {
                        "id": "1489",
                        "name": "News",
                        "subgenres": {"1527": {"id": "1527", "name": "Politics"}},
                    },
                    "1545": {
                        "id": "1545",
                        "name": "Sports",
                        "subgenres": {"1546": {"id": "1546", "name": "Soccer"}},
                    },
                }
            }
        }
    )

    assert len(taxonomy["items"]) == 4
    assert sorted(labels["sites"].keys()) == ["dk", "fi", "no", "se", "us"]
    assert labels["sites"]["se"]["1527"]["path"] == "nyheter/politik"
    assert labels["sites"]["dk"]["1546"]["path"] == "sport/fodbold"
    assert labels["sites"]["fi"]["1527"]["path"] == "uutiset/politiikka"
    assert labels["sites"]["us"]["1527"]["path"] == "news/politics"
