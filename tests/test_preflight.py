import json
from pathlib import Path

from echopress.api_export import write_api_export_manifest
from echopress.preflight import run_preflight, run_production_check


def _write_site(tmp_path: Path) -> None:
    site_dir = tmp_path / "data" / "sites"
    site_dir.mkdir(parents=True)
    (site_dir / "se.json").write_text(
        json.dumps(
            {
                "site_key": "se",
                "domain": "se.example.org",
                "bucket": "se.example.org",
                "state_bucket_env": "PODRIN_STATE_BUCKET",
                "state_prefix": "echopress",
                "apple_storefront": "se",
                "locale": "sv-SE",
                "language": "sv",
                "api_cache_control": "public,max-age=60",
            }
        ),
        encoding="utf-8",
    )


def _statuses(result):
    return {(check.name, check.status) for check in result.checks}


def test_preflight_warns_when_cursor_missing(tmp_path: Path):
    _write_site(tmp_path)
    for rel in [
        "data/state",
        "data/indexes",
        "data/archive/canonical",
        "data/archive/changes",
        "site/static/api/se",
    ]:
        (tmp_path / rel).mkdir(parents=True)

    result = run_preflight("se", root=tmp_path)

    assert result.failed is False
    assert ("api-export-cursor", "WARN") in _statuses(result)


def test_aws_config_preflight_warns_locally_and_fails_strict(monkeypatch, tmp_path: Path):
    _write_site(tmp_path)
    monkeypatch.delenv("PODRIN_AWS_ROLE_ARN", raising=False)
    monkeypatch.delenv("PODRIN_AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    monkeypatch.delenv("PODRIN_STATE_BUCKET", raising=False)

    local = run_preflight("se", root=tmp_path, aws_config=True, strict=False)
    strict = run_preflight("se", root=tmp_path, aws_config=True, strict=True)

    assert ("aws-role-arn", "WARN") in _statuses(local)
    assert ("aws-role-arn", "FAIL") in _statuses(strict)
    assert strict.failed is True


def test_aws_config_preflight_accepts_oidc_env(monkeypatch, tmp_path: Path):
    _write_site(tmp_path)
    monkeypatch.setenv("PODRIN_AWS_ROLE_ARN", "arn:aws:iam::123456789012:role/podrin-ci")
    monkeypatch.setenv("PODRIN_AWS_REGION", "eu-north-1")
    monkeypatch.setenv("PODRIN_STATE_BUCKET", "podrin-state")

    result = run_preflight("se", root=tmp_path, aws_config=True, strict=True)

    assert ("aws-role-arn", "OK") in _statuses(result)
    assert ("aws-region", "OK") in _statuses(result)
    assert ("aws-state-bucket", "OK") in _statuses(result)


def test_preflight_fails_invalid_pending_manifest(tmp_path: Path):
    _write_site(tmp_path)
    pending = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "api_export_pending.json"
    pending.parent.mkdir(parents=True)
    pending.write_text("{invalid", encoding="utf-8")

    result = run_preflight("se", root=tmp_path)

    assert result.failed is True
    assert ("pending-manifest", "FAIL") in _statuses(result)


def test_preflight_fails_when_pending_manifest_file_is_missing(tmp_path: Path):
    _write_site(tmp_path)
    write_api_export_manifest(
        "se",
        {
            "status": "pending",
            "mode": "dirty",
            "changes_run_ids": ["20260628T120000Z"],
            "podcast_uids": ["uid"],
            "files": [
                {
                    "local_path": "site/static/api/se/podcasts/example/episodes.json",
                    "s3_key": "api/se/podcasts/example/episodes.json",
                    "content_type": "application/json",
                    "cache_control": "public,max-age=60",
                }
            ],
        },
        root=tmp_path,
    )

    result = run_preflight("se", root=tmp_path)

    assert result.failed is True
    assert ("pending-file", "FAIL") in _statuses(result)


def test_preflight_allows_committed_manifest_with_missing_old_file(tmp_path: Path):
    _write_site(tmp_path)
    write_api_export_manifest(
        "se",
        {
            "status": "committed",
            "mode": "dirty",
            "changes_run_ids": ["20260628T120000Z"],
            "podcast_uids": ["uid"],
            "files": [
                {
                    "local_path": "site/static/api/se/podcasts/example/episodes.json",
                    "s3_key": "api/se/podcasts/example/episodes.json",
                    "content_type": "application/json",
                    "cache_control": "public,max-age=60",
                }
            ],
        },
        root=tmp_path,
    )

    result = run_preflight("se", root=tmp_path)

    assert ("pending-manifest", "OK") in _statuses(result)
    assert ("pending-file", "FAIL") not in _statuses(result)


def test_production_check_passes_without_strict_aws_env(monkeypatch):
    monkeypatch.delenv("PODRIN_AWS_ROLE_ARN", raising=False)
    monkeypatch.delenv("PODRIN_AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    monkeypatch.delenv("PODRIN_STATE_BUCKET", raising=False)

    result = run_production_check("se")

    assert result.failed is False
    assert ("hugo-minify", "OK") in _statuses(result)
    assert ("workflow-order:se-api-refresh", "OK") in _statuses(result)


def test_production_check_strict_fails_without_aws_env(monkeypatch):
    monkeypatch.delenv("PODRIN_AWS_ROLE_ARN", raising=False)
    monkeypatch.delenv("PODRIN_AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    monkeypatch.delenv("PODRIN_STATE_BUCKET", raising=False)

    result = run_production_check("se", strict=True)

    assert result.failed is True
    assert ("aws-role-arn", "FAIL") in _statuses(result)
