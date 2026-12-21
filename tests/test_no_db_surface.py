from pathlib import Path
import sys

NORMAL_SURFACE_FILES = [
    "Makefile",
    "test.sh",
    "echopress/cli.py",
    "echopress/charts.py",
    "echopress/feeds.py",
    "echopress/archive.py",
    "echopress/episodes_md.py",
    "echopress/deploy_api.py",
    "echopress/deploy_site.py",
    "echopress/media_health.py",
    "echopress/preflight.py",
    "echopress/state_sync.py",
    "echopress/local_scale.py",
    "scripts/export_hot_json.py",
    "scripts/local/se-scale-soak.sh",
    ".github/workflows/se-api-refresh.yml",
    ".github/workflows/se-media-health-quarterly.yml",
    ".github/workflows/se-site-build.yml",
    "README.md",
    "docs/archive-datalayer.md",
    "docs/ci-workflows.md",
    "docs/frequent-podcasts.md",
    "docs/podrin-ec2-blueprint.md",
]


def test_normal_pipeline_surface_does_not_expose_db_flags():
    root = Path(__file__).resolve().parents[1]
    forbidden = [
        "--db",
        "DB=",
        "DB_ARG",
        "echopress.db",
        "incremental-json-db",
        "prefer-db-frequent",
    ]
    for rel in NORMAL_SURFACE_FILES:
        text = (root / rel).read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, f"{needle} leaked in {rel}"


def test_cli_import_does_not_load_legacy_db_module():
    sys.modules.pop("echopress.db", None)
    import echopress.cli  # noqa: F401

    assert "echopress.db" not in sys.modules
