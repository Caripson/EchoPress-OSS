import json
from pathlib import Path

from echopress.api_export import write_api_export_manifest
from echopress.deploy_api import (
    build_deploy_api_changed_plan,
    build_deploy_api_full_plan,
    build_invalidate_api_plan,
    deploy_api,
)


def _write_site(tmp_path: Path) -> None:
    site_dir = tmp_path / "data" / "sites"
    site_dir.mkdir(parents=True)
    (site_dir / "se.json").write_text(
        json.dumps(
            {
                "site_key": "se",
                "domain": "se.example.org",
                "bucket": "se.example.org",
                "apple_storefront": "se",
                "locale": "sv-SE",
                "language": "sv",
                "api_cache_control": "public,max-age=45",
                "api_s3_prefix": "api/se/",
                "cloudfront_distribution_env": "PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE",
                "api_invalidation_paths": ["/api/se/*"],
            }
        ),
        encoding="utf-8",
    )


def test_deploy_api_full_plan_reads_bucket_from_site_config(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("S3_BUCKET", raising=False)
    monkeypatch.delenv("S3_BUCKET_SE", raising=False)
    _write_site(tmp_path)

    plan = build_deploy_api_full_plan(site="se", dry_run=True)

    assert plan.source == tmp_path / "site" / "static" / "api" / "se"
    assert plan.mode == "full"
    assert plan.bucket == "se.example.org"
    assert plan.destination == "s3://se.example.org/api/se/"
    assert "--dryrun" in plan.command
    assert "--delete" not in plan.command
    assert "s3://se.example.org" not in plan.command
    assert "s3://se.example.org/api/se/" in plan.command
    assert "public,max-age=45" in plan.command


def test_deploy_api_full_mirror_plan_uses_delete(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    plan = build_deploy_api_full_plan(site="se", dry_run=True, mirror=True)

    assert plan.mirror is True
    assert "--delete" in plan.command
    assert "s3://se.example.org/api/se/" in plan.command
    assert "s3://se.example.org" not in plan.command


def test_deploy_api_changed_plan_uses_manifest_files_without_delete(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    source = tmp_path / "site" / "static" / "api" / "se"
    source.mkdir(parents=True)
    local = source / "podcasts" / "example" / "episodes.json"
    local.parent.mkdir(parents=True)
    local.write_text("{}", encoding="utf-8")
    write_api_export_manifest(
        "se",
        {
            "mode": "dirty",
            "changes_run_ids": ["20260628T120000Z"],
            "podcast_uids": ["uid"],
            "files": [
                {
                    "local_path": "site/static/api/se/podcasts/example/episodes.json",
                    "s3_key": "api/se/podcasts/example/episodes.json",
                    "content_type": "application/json",
                    "cache_control": "public,max-age=45",
                }
            ],
        },
        root=tmp_path,
    )

    plan = build_deploy_api_changed_plan(site="se", dry_run=True)

    assert plan.mode == "changed"
    assert len(plan.commands) == 1
    command = plan.commands[0]
    assert command[:3] == ["aws", "s3", "cp"]
    assert str(local) in command
    assert "s3://se.example.org/api/se/podcasts/example/episodes.json" in command
    assert "--delete" not in command
    assert "--dryrun" in command


def test_deploy_api_changed_dry_run_does_not_call_aws(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    write_api_export_manifest(
        "se",
        {
            "mode": "dirty",
            "changes_run_ids": ["20260628T120000Z"],
            "podcast_uids": ["uid"],
            "files": [
                {
                    "local_path": "site/static/api/se/podcasts/example/episodes.json",
                    "s3_key": "api/se/podcasts/example/episodes.json",
                    "content_type": "application/json",
                    "cache_control": "public,max-age=45",
                }
            ],
        },
        root=tmp_path,
    )

    def fail_run(*args, **kwargs):
        raise AssertionError("dry-run must not call aws")

    monkeypatch.setattr("subprocess.run", fail_run)
    plan = deploy_api(site="se", dry_run=True, mode="changed")

    out = capsys.readouterr().out
    assert plan.destination == "s3://se.example.org/api/se/"
    assert "aws s3 cp" in out
    assert "--delete" not in out
    assert "--dryrun" in out


def test_deploy_api_full_dry_run_can_plan_without_existing_source(
    monkeypatch, tmp_path: Path, capsys
):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    def fail_run(*args, **kwargs):
        raise AssertionError("dry-run must not call aws")

    monkeypatch.setattr("subprocess.run", fail_run)
    plan = deploy_api(site="se", dry_run=True, mode="full")

    out = capsys.readouterr().out
    assert not plan.source.exists()
    assert plan.destination == "s3://se.example.org/api/se/"
    assert "aws s3 cp" in out
    assert "--recursive" in out
    assert "--delete" not in out
    assert "--dryrun" in out


def test_deploy_api_changed_noop_manifest_is_success(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    write_api_export_manifest(
        "se",
        {"mode": "dirty", "changes_run_ids": ["20260628T120000Z"], "podcast_uids": [], "files": []},
        root=tmp_path,
    )

    plan = deploy_api(site="se", dry_run=True, mode="changed")

    out = capsys.readouterr().out
    assert plan.commands == []
    assert "no changed API files to deploy" in out


def test_deploy_api_changed_ignores_committed_manifest(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.chdir(tmp_path)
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
                    "cache_control": "public,max-age=45",
                }
            ],
        },
        root=tmp_path,
    )

    plan = deploy_api(site="se", dry_run=True, mode="changed")

    out = capsys.readouterr().out
    assert plan.commands == []
    assert "status=committed" in out


def test_deploy_api_changed_rejects_manifest_key_outside_site_prefix(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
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
                    "s3_key": "api/us/podcasts/example/episodes.json",
                    "content_type": "application/json",
                    "cache_control": "public,max-age=45",
                }
            ],
        },
        root=tmp_path,
    )

    try:
        build_deploy_api_changed_plan(site="se", dry_run=True)
    except SystemExit as exc:
        assert "outside api/se/" in str(exc)
    else:
        raise AssertionError("manifest outside site prefix should fail")


def test_invalidate_api_plan_uses_site_config_paths(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    monkeypatch.setenv("PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE", "DIST123")

    plan = build_invalidate_api_plan(site="se", dry_run=True)

    assert plan.distribution_id == "DIST123"
    assert plan.paths == ["/api/se/*"]
    assert plan.command == [
        "aws",
        "cloudfront",
        "create-invalidation",
        "--distribution-id",
        "DIST123",
        "--paths",
        "/api/se/*",
    ]


def test_invalidate_api_plan_warns_when_distribution_missing(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    monkeypatch.delenv("PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE", raising=False)

    plan = build_invalidate_api_plan(site="se", dry_run=True)

    assert plan.command == []
    assert "PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE" in str(plan.message)
