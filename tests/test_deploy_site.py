import json
from pathlib import Path

from echopress.deploy_site import (
    build_deploy_site_changed_plan,
    build_deploy_site_full_plan,
    deploy_site,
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


def _write_chart_update(tmp_path: Path, payload: dict) -> None:
    path = tmp_path / "data" / "state" / "runs" / "sites" / "se" / "chart_update.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_public_file(tmp_path: Path, rel_path: str) -> Path:
    path = tmp_path / "site" / "public" / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("ok", encoding="utf-8")
    return path


def test_deploy_site_full_plan_uses_recursive_copy_without_delete(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    plan = build_deploy_site_full_plan(site="se", dry_run=True)

    assert plan.mode == "full"
    assert plan.command[:3] == ["aws", "s3", "cp"]
    assert str(tmp_path / "site" / "public") in plan.command
    assert "s3://se.example.org" in plan.command
    assert "--recursive" in plan.command
    assert "--delete" not in plan.command
    assert "--dryrun" in plan.command


def test_deploy_site_full_mirror_plan_uses_sync_delete(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    plan = build_deploy_site_full_plan(site="se", dry_run=True, mirror=True)

    assert plan.mirror is True
    assert plan.command[:3] == ["aws", "s3", "sync"]
    assert "--delete" in plan.command
    assert "--dryrun" in plan.command


def test_deploy_site_changed_plan_copies_only_changed_static_pages(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    for rel in [
        "se/index.html",
        "se/index.json",
        "se/chart/index.html",
        "se/charts/index.html",
        "se/genres/index.html",
        "se/genres/nyheter/index.html",
        "se/genres/nyheter/index.xml",
        "se/pod/123/example/index.html",
        "se/api/se/index.json",
    ]:
        _write_public_file(tmp_path, rel)
    _write_chart_update(
        tmp_path,
        {
            "site_key": "se",
            "scoped": True,
            "changed": True,
            "changed_genres": ["Nyheter"],
            "touched_podcast_ids": ["123"],
        },
    )

    plan = build_deploy_site_changed_plan(site="se", dry_run=True)
    flat = "\n".join(" ".join(command) for command in plan.commands)

    assert plan.mode == "changed"
    assert plan.commands
    assert all(command[:3] == ["aws", "s3", "cp"] for command in plan.commands)
    assert "aws s3 sync" not in flat
    assert "--delete" not in flat
    assert "s3://se.example.org/se/index.html" in flat
    assert "s3://se.example.org/se/charts/index.html" in flat
    assert "s3://se.example.org/se/genres/nyheter/index.html" in flat
    assert "s3://se.example.org/se/pod/123/example/index.html" in flat
    assert "s3://se.example.org/se/api/se/index.json" not in flat


def test_deploy_site_changed_plan_uses_nested_category_paths(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    for rel in [
        "se/index.html",
        "se/genres/index.html",
        "se/genres/nyheter/politik/index.html",
        "se/genres/nyheter/politik/index.xml",
    ]:
        _write_public_file(tmp_path, rel)
    _write_chart_update(
        tmp_path,
        {
            "site_key": "se",
            "scoped": True,
            "changed": True,
            "changed_genres": ["Politik"],
            "changed_category_paths": ["nyheter/politik"],
            "touched_podcast_ids": [],
        },
    )

    plan = build_deploy_site_changed_plan(site="se", dry_run=True)
    flat = "\n".join(" ".join(command) for command in plan.commands)

    assert "s3://se.example.org/se/genres/nyheter/politik/index.html" in flat
    assert "s3://se.example.org/se/genres/politik/index.html" not in flat


def test_deploy_site_changed_noop_manifest_is_success(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    _write_chart_update(
        tmp_path,
        {
            "site_key": "se",
            "scoped": True,
            "changed": False,
            "changed_genres": [],
            "touched_podcast_ids": [],
        },
    )

    plan = deploy_site(site="se", dry_run=True, mode="changed")

    out = capsys.readouterr().out
    assert plan.commands == []
    assert "no chart changes" in out


def test_deploy_site_changed_requires_scoped_manifest(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    _write_chart_update(
        tmp_path,
        {
            "site_key": "se",
            "changed": True,
            "changed_genres": ["Nyheter"],
            "touched_podcast_ids": ["123"],
        },
    )

    try:
        build_deploy_site_changed_plan(site="se", dry_run=True)
    except SystemExit as exc:
        assert "not scoped" in str(exc)
    else:
        raise AssertionError("unscoped chart update should not drive changed site deploy")
