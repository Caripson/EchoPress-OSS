from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .file_state import atomic_write_json, read_json
from .sites import load_site, site_key_from_args

STATE_SYNC_PATHS = (
    "data/state",
    "data/indexes",
    "data/archive/canonical",
    "data/archive/changes",
)


@dataclass(frozen=True)
class StateSyncMapping:
    local_path: Path
    remote_uri: str


@dataclass(frozen=True)
class StateSyncPlan:
    site_key: str
    action: str
    bucket: str
    prefix: str
    mappings: list[StateSyncMapping]
    commands: list[list[str]]
    dry_run: bool
    delete: bool
    mirror: bool = False
    metadata_path: Path | None = None


def _clean_prefix(value: str) -> str:
    return str(value or "").strip().strip("/")


def _remote_uri(bucket: str, prefix: str, rel: str) -> str:
    clean_rel = str(rel).strip().strip("/")
    clean_prefix = _clean_prefix(prefix)
    if clean_prefix:
        return f"s3://{bucket}/{clean_prefix}/{clean_rel}/"
    return f"s3://{bucket}/{clean_rel}/"


def _state_backend(site_key: str, *, root: Path | None = None) -> tuple[str, str]:
    site = load_site(site_key, root=root)
    bucket_env = site.state_bucket_env or "PODRIN_STATE_BUCKET"
    bucket = (
        os.getenv(bucket_env)
        or os.getenv("PODRIN_STATE_BUCKET")
        or site.state_bucket
        or site.bucket
    )
    prefix = os.getenv("PODRIN_STATE_PREFIX") or site.state_prefix or "echopress"
    bucket = str(bucket or "").strip()
    prefix = _clean_prefix(prefix)
    if not bucket:
        raise SystemExit(
            f"State bucket is not configured for site={site_key}. "
            f"Set {bucket_env} or data/sites/{site_key}.json state_bucket."
        )
    return bucket, prefix


def state_sync_last_pull_path(*, root: Path | None = None) -> Path:
    return (
        (root or Path.cwd()).resolve() / "data" / "state" / "runs" / "state_sync" / "last_pull.json"
    )


def read_state_sync_last_pull(*, root: Path | None = None) -> dict[str, Any]:
    data = read_json(state_sync_last_pull_path(root=root), default={})
    return data if isinstance(data, dict) else {}


def write_state_sync_last_pull(plan: StateSyncPlan, *, root: Path | None = None) -> Path:
    path = state_sync_last_pull_path(root=root)
    payload = {
        "site_key": plan.site_key,
        "pulled_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "state_bucket": plan.bucket,
        "state_prefix": plan.prefix,
        "included_paths": list(STATE_SYNC_PATHS),
    }
    atomic_write_json(path, payload)
    return path


def _last_pull_is_recent(plan: StateSyncPlan, *, root: Path | None = None) -> bool:
    data = read_state_sync_last_pull(root=root)
    if not data:
        return False
    if str(data.get("site_key") or "") != plan.site_key:
        return False
    if str(data.get("state_bucket") or "") != plan.bucket:
        return False
    if str(data.get("state_prefix") or "") != plan.prefix:
        return False
    pulled_at = str(data.get("pulled_at") or "").strip()
    try:
        if pulled_at.endswith("Z"):
            pulled_at = pulled_at.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(pulled_at)
    except ValueError:
        return False
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - parsed.astimezone(timezone.utc) <= timedelta(hours=24)


def _require_mirror_confirmation(plan: StateSyncPlan, *, root: Path | None = None) -> None:
    if not plan.mirror or plan.action != "push":
        return
    if os.getenv("CONFIRM_STATE_MIRROR") == "1":
        return
    if _last_pull_is_recent(plan, root=root):
        return
    raise SystemExit(
        "state push --mirror requires CONFIRM_STATE_MIRROR=1 or a state-pull from the "
        "same bucket/prefix within the last 24 hours"
    )


def build_state_sync_plan(
    action: str,
    *,
    site: str | None = None,
    country: str | None = None,
    root: Path | None = None,
    dry_run: bool = False,
    delete: bool = False,
    mirror: bool = False,
) -> StateSyncPlan:
    if action not in {"pull", "push", "plan"}:
        raise ValueError(f"Unsupported state sync action: {action}")
    if mirror and action == "pull":
        raise ValueError("state pull does not support mirror mode")
    root_path = (root or Path.cwd()).resolve()
    site_key = site_key_from_args(site, country)
    bucket, prefix = _state_backend(site_key, root=root_path)
    mappings: list[StateSyncMapping] = []
    commands: list[list[str]] = []
    effective_delete = bool(delete or mirror)
    command_action = "push" if action == "plan" and mirror else action
    for rel in STATE_SYNC_PATHS:
        local = root_path / rel
        remote = _remote_uri(bucket, prefix, rel)
        mappings.append(StateSyncMapping(local_path=local, remote_uri=remote))
        if action == "plan" and not mirror:
            continue
        if command_action == "pull":
            command = ["aws", "s3", "sync", remote, f"{local}/"]
        else:
            command = ["aws", "s3", "sync", f"{local}/", remote]
        if effective_delete:
            command.append("--delete")
        if dry_run:
            command.append("--dryrun")
        commands.append(command)
    return StateSyncPlan(
        site_key=site_key,
        action=action,
        bucket=bucket,
        prefix=prefix,
        mappings=mappings,
        commands=commands,
        dry_run=dry_run,
        delete=effective_delete,
        mirror=bool(mirror),
        metadata_path=state_sync_last_pull_path(root=root_path),
    )


def print_state_sync_plan(plan: StateSyncPlan) -> None:
    print(
        f"[state] action={plan.action} site={plan.site_key} "
        f"bucket={plan.bucket} prefix={plan.prefix or '(root)'} "
        f"mirror={int(plan.mirror)} delete={int(plan.delete)}"
    )
    for mapping in plan.mappings:
        print(f"[state] map {mapping.local_path}/ <-> {mapping.remote_uri}")
    for command in plan.commands:
        print(" ".join(command))


def run_state_sync(
    action: str,
    *,
    site: str | None = None,
    country: str | None = None,
    root: Path | None = None,
    dry_run: bool = False,
    delete: bool = False,
    mirror: bool = False,
) -> StateSyncPlan:
    plan = build_state_sync_plan(
        action,
        site=site,
        country=country,
        root=root,
        dry_run=dry_run,
        delete=delete,
        mirror=mirror,
    )
    print_state_sync_plan(plan)
    if action == "plan" or dry_run:
        return plan
    _require_mirror_confirmation(plan, root=root)
    if action == "push" and not read_state_sync_last_pull(root=root):
        print("[state] warning: no last state-pull metadata found before push")
    if shutil.which("aws") is None:
        raise SystemExit("AWS CLI is required for state sync. Re-run with DRY_RUN=1 to inspect.")
    for mapping in plan.mappings:
        if action == "pull":
            mapping.local_path.mkdir(parents=True, exist_ok=True)
        elif not mapping.local_path.exists():
            print(f"[state] skip missing local path: {mapping.local_path}")
            continue
        command = plan.commands[plan.mappings.index(mapping)]
        subprocess.run(command, check=True)
    if action == "pull":
        metadata_path = write_state_sync_last_pull(plan, root=root)
        print(f"[state] wrote last_pull={metadata_path}")
    return plan
