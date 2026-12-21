import os
from pathlib import Path

import pytest

from echopress.deploy_api import build_deploy_api_full_plan
from echopress.deploy_site import build_deploy_site_plan
from echopress.sites import load_site


@pytest.mark.parametrize("site", ["se", "us", "fi", "dk", "no"])
def test_clean_checkout_has_no_upload_destination(monkeypatch, site, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(f"S3_BUCKET_{site.upper()}", raising=False)
    monkeypatch.delenv("S3_BUCKET", raising=False)
    assert not load_site(site, root=root).bucket
    for planner in [build_deploy_api_full_plan, build_deploy_site_plan]:
        with pytest.raises(SystemExit, match="bucket is not configured"):
            planner(site=site, dry_run=True)


def test_preview_does_not_stop_existing_processes():
    script = (Path(__file__).resolve().parents[1] / "test.sh").read_text()
    assert "kill -9" not in script
    assert "fuser -k" not in script
    assert "--bind 127.0.0.1" in script


def test_environment_bucket_overrides_site_defaults(monkeypatch):
    monkeypatch.setenv("S3_BUCKET", "example-shared")
    monkeypatch.setenv("S3_BUCKET_SE", "example-local")
    assert load_site("se").bucket == "example-local"
    assert load_site("dk").bucket == os.environ["S3_BUCKET"]
