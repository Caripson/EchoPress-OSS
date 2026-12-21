import json
from pathlib import Path

import pytest

from echopress.state_sync import (
    STATE_SYNC_PATHS,
    build_state_sync_plan,
    read_state_sync_last_pull,
    run_state_sync,
)


def _write_site(
    tmp_path: Path, *, site_key: str = "se", state_bucket: str = "state-bucket"
) -> None:
    site_dir = tmp_path / "data" / "sites"
    site_dir.mkdir(parents=True)
    (site_dir / f"{site_key}.json").write_text(
        json.dumps(
            {
                "site_key": site_key,
                "domain": f"{site_key}.example.org",
                "bucket": "site-bucket" if site_key == "se" else "",
                "state_bucket": state_bucket,
                "state_bucket_env": "PODRIN_STATE_BUCKET",
                "state_prefix": "echopress",
                "apple_storefront": site_key,
                "locale": "sv-SE",
                "language": "sv",
            }
        ),
        encoding="utf-8",
    )


def test_state_sync_plan_uses_expected_prefixes_and_excludes_raw(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PODRIN_STATE_BUCKET", raising=False)
    _write_site(tmp_path)

    plan = build_state_sync_plan("push", site="se", dry_run=True)

    assert plan.bucket == "state-bucket"
    assert plan.prefix == "echopress"
    assert [str(path) for path in STATE_SYNC_PATHS] == [
        "data/state",
        "data/indexes",
        "data/archive/canonical",
        "data/archive/changes",
    ]
    assert all("data/archive/raw" not in mapping.remote_uri for mapping in plan.mappings)
    assert plan.commands[0] == [
        "aws",
        "s3",
        "sync",
        f"{tmp_path}/data/state/",
        "s3://state-bucket/echopress/data/state/",
        "--dryrun",
    ]


def test_state_sync_bucket_and_prefix_can_come_from_env(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    monkeypatch.setenv("PODRIN_STATE_BUCKET", "env-state")
    monkeypatch.setenv("PODRIN_STATE_PREFIX", "custom/prefix")

    plan = build_state_sync_plan("pull", site="se", dry_run=True)

    assert plan.bucket == "env-state"
    assert plan.prefix == "custom/prefix"
    assert plan.commands[0] == [
        "aws",
        "s3",
        "sync",
        "s3://env-state/custom/prefix/data/state/",
        f"{tmp_path}/data/state/",
        "--dryrun",
    ]


def test_state_sync_dry_run_does_not_call_aws(monkeypatch, tmp_path: Path, capsys):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    def fail_run(*args, **kwargs):
        raise AssertionError("dry-run must not call aws")

    monkeypatch.setattr("subprocess.run", fail_run)
    plan = run_state_sync("push", site="se", dry_run=True)

    out = capsys.readouterr().out
    assert plan.dry_run is True
    assert "aws s3 sync" in out
    assert "--dryrun" in out


def test_state_pull_writes_last_pull_metadata(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/aws")

    def fake_run(command, check):
        assert command[:3] == ["aws", "s3", "sync"]

    monkeypatch.setattr("subprocess.run", fake_run)

    run_state_sync("pull", site="se")

    metadata = read_state_sync_last_pull(root=tmp_path)
    assert metadata["site_key"] == "se"
    assert metadata["state_bucket"] == "state-bucket"
    assert metadata["state_prefix"] == "echopress"
    assert metadata["included_paths"] == list(STATE_SYNC_PATHS)


def test_state_push_mirror_plan_uses_delete_only_on_known_prefixes(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    plan = build_state_sync_plan("push", site="se", dry_run=True, mirror=True)

    assert plan.mirror is True
    assert plan.delete is True
    assert len(plan.commands) == len(STATE_SYNC_PATHS)
    for command, rel in zip(plan.commands, STATE_SYNC_PATHS):
        assert command[:3] == ["aws", "s3", "sync"]
        assert command[3] == f"{tmp_path}/{rel}/"
        assert command[4] == f"s3://state-bucket/echopress/{rel}/"
        assert command[4] != "s3://state-bucket/"
        assert "--delete" in command
        assert "--dryrun" in command


def test_state_push_mirror_requires_confirmation_or_recent_pull(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)

    with pytest.raises(SystemExit, match="CONFIRM_STATE_MIRROR=1"):
        run_state_sync("push", site="se", mirror=True)


def test_state_push_mirror_allows_explicit_confirmation(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    _write_site(tmp_path)
    for rel in STATE_SYNC_PATHS:
        (tmp_path / rel).mkdir(parents=True)
    monkeypatch.setenv("CONFIRM_STATE_MIRROR", "1")
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/aws")
    calls = []

    def fake_run(command, check):
        calls.append(command)

    monkeypatch.setattr("subprocess.run", fake_run)

    run_state_sync("push", site="se", mirror=True)

    assert calls
    assert all("--delete" in command for command in calls)


def test_state_sync_errors_when_bucket_missing(monkeypatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PODRIN_STATE_BUCKET", raising=False)
    _write_site(tmp_path, site_key="xx", state_bucket="")

    with pytest.raises(SystemExit, match="State bucket is not configured"):
        build_state_sync_plan("push", site="xx", dry_run=True)
