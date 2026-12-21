from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import load_settings
from .sites import load_site, site_key_from_args
from .utils import ascii_slug


@dataclass(frozen=True)
class DeploySitePlan:
    site_key: str
    source: Path
    bucket: str
    destination: str
    commands: list[list[str]] = field(default_factory=list)
    dry_run: bool = False
    mode: str = "changed"
    mirror: bool = False
    manifest_path: Path | None = None
    invalidation_paths: list[str] = field(default_factory=list)
    skipped_paths: list[str] = field(default_factory=list)
    message: str | None = None

    @property
    def command(self) -> list[str]:
        return self.commands[0] if self.commands else []


def _site_bucket(site_key: str) -> str:
    settings = load_settings()
    site = load_site(site_key)
    bucket = os.getenv(f"S3_BUCKET_{site_key.upper()}") or settings.s3_bucket or site.bucket
    if not bucket:
        raise SystemExit(f"S3 bucket is not configured for site={site_key}")
    return bucket


def _cloudfront_distribution_id(site_key: str) -> str:
    settings = load_settings()
    site = load_site(site_key)
    return (
        os.getenv(site.cloudfront_distribution_env or "")
        or os.getenv(f"CLOUDFRONT_DISTRIBUTION_ID_{site_key.upper()}")
        or (settings.cloudfront_distribution_id or "")
    )


def _chart_update_path(root: Path, site_key: str) -> Path:
    return root / "data" / "state" / "runs" / "sites" / site_key / "chart_update.json"


def _read_scoped_chart_update(root: Path, site_key: str) -> tuple[Path, dict]:
    path = _chart_update_path(root, site_key)
    if not path.exists():
        raise SystemExit(
            f"No scoped chart update manifest found for site={site_key}; "
            "run static-refresh-partial first"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SystemExit(
            f"Could not read chart update manifest for site={site_key}: {exc}"
        ) from exc
    if not data.get("scoped"):
        raise SystemExit(
            f"Chart update manifest is not scoped for site={site_key}; "
            "run static-refresh-partial before deploy-site-changed"
        )
    return path, data


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = value.strip("/")
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return result


def _base_changed_paths(site_key: str) -> list[str]:
    return [
        f"{site_key}/index.html",
        f"{site_key}/index.json",
        f"{site_key}/index.xml",
        f"{site_key}/chart/index.html",
        f"{site_key}/charts/index.html",
        f"{site_key}/genres/index.html",
        f"{site_key}/genres/index.xml",
        f"{site_key}/search-index.json",
        f"{site_key}/sitemap.xml",
    ]


def _category_paths(site_key: str, categories: list[str]) -> list[str]:
    paths: list[str] = []
    for category in categories:
        slug = "/".join(
            ascii_slug(part) for part in str(category).strip("/").split("/") if ascii_slug(part)
        )
        if not slug:
            continue
        paths.append(f"{site_key}/genres/{slug}/index.html")
        paths.append(f"{site_key}/genres/{slug}/index.xml")
    return paths


def _podcast_paths(public_dir: Path, site_key: str, podcast_ids: list[str]) -> list[str]:
    paths: list[str] = []
    site_public = public_dir / site_key
    for podcast_id in podcast_ids:
        pid = str(podcast_id).strip()
        if not pid:
            continue
        pod_root = site_public / "pod" / pid
        if not pod_root.exists():
            continue
        for item in sorted(pod_root.rglob("*")):
            if item.is_file():
                paths.append(item.relative_to(public_dir).as_posix())
    return paths


def _copy_command(
    *,
    public_dir: Path,
    bucket: str,
    rel_path: str,
    cache_control: str,
    dry_run: bool,
) -> list[str]:
    command = [
        "aws",
        "s3",
        "cp",
        str(public_dir / rel_path),
        f"s3://{bucket}/{rel_path}",
        "--cache-control",
        cache_control,
    ]
    if dry_run:
        command.append("--dryrun")
    return command


def build_deploy_site_full_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mirror: bool = False,
) -> DeploySitePlan:
    site_key = site_key_from_args(site, country)
    settings = load_settings()
    public_dir = settings.site_dir / "public"
    bucket = _site_bucket(site_key)
    destination = f"s3://{bucket}"
    cache_control = "public,max-age=3600"
    if mirror:
        command = [
            "aws",
            "s3",
            "sync",
            str(public_dir),
            destination,
            "--cache-control",
            cache_control,
            "--delete",
        ]
    else:
        command = [
            "aws",
            "s3",
            "cp",
            str(public_dir),
            destination,
            "--recursive",
            "--cache-control",
            cache_control,
        ]
    if dry_run:
        command.append("--dryrun")
    return DeploySitePlan(
        site_key=site_key,
        source=public_dir,
        bucket=bucket,
        destination=destination,
        commands=[command],
        dry_run=dry_run,
        mode="full",
        mirror=mirror,
        invalidation_paths=["/*"],
    )


def build_deploy_site_changed_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
) -> DeploySitePlan:
    site_key = site_key_from_args(site, country)
    settings = load_settings()
    root = Path.cwd().resolve()
    public_dir = settings.site_dir / "public"
    bucket = _site_bucket(site_key)
    destination = f"s3://{bucket}"
    manifest_path, manifest = _read_scoped_chart_update(root, site_key)
    if not manifest.get("changed"):
        return DeploySitePlan(
            site_key=site_key,
            source=public_dir,
            bucket=bucket,
            destination=destination,
            dry_run=dry_run,
            mode="changed",
            manifest_path=manifest_path,
            message="no chart changes; no site files to deploy",
        )
    categories = [
        str(item)
        for item in (
            manifest.get("changed_category_paths")
            or manifest.get("touched_category_paths")
            or manifest.get("changed_genres")
            or manifest.get("touched_genres")
            or []
        )
        if str(item).strip()
    ]
    podcast_ids = [
        str(item) for item in manifest.get("touched_podcast_ids", []) if str(item).strip()
    ]
    wanted = _dedupe(
        _base_changed_paths(site_key)
        + _category_paths(site_key, categories)
        + _podcast_paths(public_dir, site_key, podcast_ids)
    )
    commands: list[list[str]] = []
    skipped: list[str] = []
    cache_control = "public,max-age=3600"
    for rel_path in wanted:
        if rel_path.split("/", 2)[1:2] == ["api"]:
            skipped.append(rel_path)
            continue
        local_path = public_dir / rel_path
        if not local_path.is_file():
            skipped.append(rel_path)
            continue
        commands.append(
            _copy_command(
                public_dir=public_dir,
                bucket=bucket,
                rel_path=rel_path,
                cache_control=cache_control,
                dry_run=dry_run,
            )
        )
    message = None
    if not commands:
        message = "no existing changed site files to deploy"
    return DeploySitePlan(
        site_key=site_key,
        source=public_dir,
        bucket=bucket,
        destination=destination,
        commands=commands,
        dry_run=dry_run,
        mode="changed",
        manifest_path=manifest_path,
        invalidation_paths=[f"/{rel_path}" for rel_path in wanted if rel_path not in skipped],
        skipped_paths=skipped,
        message=message,
    )


def build_deploy_site_plan(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mode: str = "full",
    mirror: bool = False,
) -> DeploySitePlan:
    if mode == "full":
        return build_deploy_site_full_plan(
            site=site,
            country=country,
            dry_run=dry_run,
            mirror=mirror,
        )
    if mode == "changed":
        return build_deploy_site_changed_plan(site=site, country=country, dry_run=dry_run)
    raise ValueError(f"Unsupported deploy-site mode: {mode}")


def _run_invalidation(plan: DeploySitePlan) -> None:
    distribution_id = _cloudfront_distribution_id(plan.site_key)
    if not distribution_id or not plan.invalidation_paths:
        return
    subprocess.run(
        [
            "aws",
            "cloudfront",
            "create-invalidation",
            "--distribution-id",
            distribution_id,
            "--paths",
            *plan.invalidation_paths,
        ],
        check=True,
    )


def deploy_site(
    *,
    site: str | None = None,
    country: str | None = None,
    dry_run: bool = False,
    mode: str = "full",
    mirror: bool = False,
) -> DeploySitePlan:
    plan = build_deploy_site_plan(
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
            print(f"[deploy-site] {plan.message}")
        return plan
    if plan.mode == "full" and not plan.source.exists():
        raise SystemExit(f"Site source not found for site={plan.site_key}: {plan.source}")
    if plan.mode == "full" and plan.mirror and os.getenv("CONFIRM_SITE_MIRROR") != "1":
        raise SystemExit("Site mirror deploy requires CONFIRM_SITE_MIRROR=1")
    if plan.commands and shutil.which("aws") is None:
        raise SystemExit("AWS CLI is required for deploy-site. Re-run with DRY_RUN=1 to inspect.")
    for command in plan.commands:
        if plan.mode == "changed":
            local_path = Path(command[3])
            if not local_path.exists():
                raise SystemExit(f"Changed site file not found: {local_path}")
        subprocess.run(command, check=True)
    if plan.commands:
        _run_invalidation(plan)
    if plan.message:
        print(f"[deploy-site] {plan.message}")
    return plan
