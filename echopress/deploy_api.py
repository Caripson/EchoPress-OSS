from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .api_export import api_export_manifest_status, read_api_export_manifest
from .config import load_settings
from .sites import load_site, site_key_from_args


@dataclass(frozen=True)
class DeployApiPlan:
    site_key: str
    source: Path
    bucket: str
    destination: str
    command: list[str]
    dry_run: bool
    commands: list[list[str]] = field(default_factory=list)
    mode: str = "changed"
    mirror: bool = False
    manifest_path: Path | None = None
    message: str | None = None


@dataclass(frozen=True)
class InvalidateApiPlan:
    site_key: str
    distribution_id: str
    paths: list[str]
    command: list[str]
    dry_run: bool
    message: str | None = None


def _site_bucket(site_key: str) -> str:
    settings = load_settings()
    site = load_site(site_key)
    bucket = os.getenv(f"S3_BUCKET_{site_key.upper()}") or settings.s3_bucket or site.bucket
    if not bucket:
        raise SystemExit(f"S3 bucket is not configured for site={site_key}")
    return bucket


def build_deploy_api_full_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mirror: bool = False,
) -> DeployApiPlan:
    site_key = site_key_from_args(site, country)
    settings = load_settings()
    site_config = load_site(site_key)
    api_prefix = site_config.api_s3_prefix
    source = settings.site_dir / "static" / api_prefix.rstrip("/")
    bucket = _site_bucket(site_key)
    destination = f"s3://{bucket}/{api_prefix}"
    cache_control = site_config.api_cache_control or "public,max-age=60"
    if mirror:
        command = [
            "aws",
            "s3",
            "sync",
            f"{source}/",
            destination,
            "--cache-control",
            cache_control,
            "--content-type",
            "application/json",
            "--delete",
        ]
    else:
        command = [
            "aws",
            "s3",
            "cp",
            f"{source}/",
            destination,
            "--recursive",
            "--cache-control",
            cache_control,
            "--content-type",
            "application/json",
        ]
    if dry_run:
        command.append("--dryrun")
    return DeployApiPlan(
        site_key=site_key,
        source=source,
        bucket=bucket,
        destination=destination,
        command=command,
        commands=[command],
        dry_run=dry_run,
        mode="full",
        mirror=mirror,
    )


def build_deploy_api_changed_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
) -> DeployApiPlan:
    site_key = site_key_from_args(site, country)
    settings = load_settings()
    root = Path.cwd().resolve()
    bucket = _site_bucket(site_key)
    site_config = load_site(site_key)
    api_prefix = site_config.api_s3_prefix
    source = settings.site_dir / "static" / api_prefix.rstrip("/")
    destination = f"s3://{bucket}/{api_prefix}"
    manifest_path = (
        root / "data" / "state" / "runs" / "sites" / site_key / "api_export_pending.json"
    )
    manifest = read_api_export_manifest(site_key, root=root)
    status = api_export_manifest_status(manifest) if manifest else ""
    files = manifest.get("files", []) if isinstance(manifest, dict) else []
    commands: list[list[str]] = []
    if status in {"pending", "noop"}:
        for item in files or []:
            if not isinstance(item, dict):
                continue
            rel = str(item.get("local_path") or "").strip()
            key = str(item.get("s3_key") or "").strip()
            if not rel or not key:
                continue
            if not key.startswith(api_prefix):
                raise SystemExit(f"Changed API manifest key is outside {api_prefix}: {key}")
            command = [
                "aws",
                "s3",
                "cp",
                str(root / rel),
                f"s3://{bucket}/{key}",
                "--cache-control",
                str(item.get("cache_control") or site_config.api_cache_control),
                "--content-type",
                str(item.get("content_type") or "application/json"),
            ]
            if dry_run:
                command.append("--dryrun")
            commands.append(command)
    message = None
    if not manifest:
        message = "no pending API export manifest"
    elif status not in {"pending", "noop"}:
        message = f"pending API export manifest status={status}; nothing to deploy"
    elif not commands:
        message = "no changed API files to deploy"
    return DeployApiPlan(
        site_key=site_key,
        source=source,
        bucket=bucket,
        destination=destination,
        command=commands[0] if commands else [],
        commands=commands,
        dry_run=dry_run,
        mode="changed",
        manifest_path=manifest_path,
        message=message,
    )


def build_invalidate_api_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
) -> InvalidateApiPlan:
    site_key = site_key_from_args(site, country)
    site_config = load_site(site_key)
    distribution_env = site_config.cloudfront_distribution_env
    distribution_id = os.getenv(distribution_env or "")
    paths = site_config.api_invalidation_paths or [f"/{site_config.api_s3_prefix.rstrip('/')}/*"]
    command: list[str] = []
    message = None
    if distribution_id:
        command = [
            "aws",
            "cloudfront",
            "create-invalidation",
            "--distribution-id",
            distribution_id,
            "--paths",
            *paths,
        ]
    else:
        message = f"CloudFront distribution id is not configured; set {distribution_env}"
    return InvalidateApiPlan(
        site_key=site_key,
        distribution_id=distribution_id,
        paths=paths,
        command=command,
        dry_run=dry_run,
        message=message,
    )


def invalidate_api(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
) -> InvalidateApiPlan:
    plan = build_invalidate_api_plan(site=site, country=country, dry_run=dry_run)
    if dry_run:
        if plan.command:
            print(" ".join(plan.command))
        if plan.message:
            print(f"[invalidate-api] {plan.message}")
        return plan
    if plan.message:
        raise SystemExit(plan.message)
    if shutil.which("aws") is None:
        raise SystemExit("AWS CLI is required for invalidate-api. Re-run with DRY_RUN=1.")
    subprocess.run(plan.command, check=True)
    return plan


def build_deploy_api_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mode: str = "changed",
    mirror: bool = False,
) -> DeployApiPlan:
    if mode == "full":
        return build_deploy_api_full_plan(
            site=site,
            country=country,
            dry_run=dry_run,
            mirror=mirror,
        )
    if mode == "changed":
        return build_deploy_api_changed_plan(site=site, country=country, dry_run=dry_run)
    raise ValueError(f"Unsupported deploy-api mode: {mode}")


def deploy_api(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mode: str = "changed",
    mirror: bool = False,
) -> DeployApiPlan:
    plan = build_deploy_api_plan(
        site=site,
        country=country,
        dry_run=dry_run,
        mode=mode,
        mirror=mirror,
    )
    if dry_run:
        for command in plan.commands:
            print(" ".join(command))
        if plan.message:
            print(f"[deploy-api] {plan.message}")
        return plan
    if plan.mode == "full" and not plan.source.exists():
        raise SystemExit(f"API source not found for site={plan.site_key}: {plan.source}")
    if plan.mode == "full" and plan.mirror and os.getenv("CONFIRM_API_MIRROR") != "1":
        raise SystemExit("Full API mirror deploy requires CONFIRM_API_MIRROR=1")
    if plan.commands and shutil.which("aws") is None:
        raise SystemExit("AWS CLI is required for deploy-api. Re-run with DRY_RUN=1 to inspect.")
    for command in plan.commands:
        if plan.mode == "changed":
            local_path = Path(command[3])
            if not local_path.exists():
                raise SystemExit(f"Changed API file not found: {local_path}")
        subprocess.run(command, check=True)
    if plan.message:
        print(f"[deploy-api] {plan.message}")
    return plan
