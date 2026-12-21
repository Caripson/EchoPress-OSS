from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import load_settings
from .api_export import api_export_pending_manifest_path, api_export_state_path
from .sites import load_site, site_key_from_args
from .state_sync import STATE_SYNC_PATHS, read_state_sync_last_pull

NORMAL_SURFACE_FILES = (
    "Makefile",
    "test.sh",
    "echopress/cli.py",
    "echopress/charts.py",
    "echopress/feeds.py",
    "echopress/archive.py",
    "echopress/episodes_md.py",
    "echopress/deploy_api.py",
    "echopress/media_health.py",
    "echopress/preflight.py",
    "echopress/state_sync.py",
    ".github/workflows/se-api-refresh.yml",
    ".github/workflows/se-media-health-quarterly.yml",
    ".github/workflows/se-site-build.yml",
    "README.md",
    "docs/archive-datalayer.md",
    "docs/ci-workflows.md",
    "docs/frequent-podcasts.md",
    "docs/podrin-ec2-blueprint.md",
)


@dataclass(frozen=True)
class PreflightCheck:
    status: str
    name: str
    message: str


@dataclass
class PreflightResult:
    site_key: str
    checks: list[PreflightCheck] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return any(check.status == "FAIL" for check in self.checks)


def _add(result: PreflightResult, status: str, name: str, message: str) -> None:
    result.checks.append(PreflightCheck(status=status, name=name, message=message))


def _load_manifest(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, str(exc)
    if not isinstance(data, dict):
        return None, "manifest root is not an object"
    return data, None


def _check_site_config(result: PreflightResult, *, root: Path, site_key: str) -> None:
    path = root / "data" / "sites" / f"{site_key}.json"
    site = load_site(site_key, root=root)
    if path.exists():
        _add(result, "OK", "site-config", f"{path} exists")
    else:
        _add(result, "FAIL", "site-config", f"{path} is missing")
    if site.domain:
        _add(result, "OK", "site-domain", f"domain={site.domain}")
    else:
        _add(result, "FAIL", "site-domain", "site domain is missing")
    if site.bucket:
        _add(result, "OK", "site-bucket", f"bucket={site.bucket}")
    else:
        _add(result, "WARN", "site-bucket", f"set S3_BUCKET_{site_key.upper()} before deploying")
    state_bucket = os.getenv(site.state_bucket_env or "PODRIN_STATE_BUCKET") or site.state_bucket
    if state_bucket:
        _add(result, "OK", "state-bucket", "state bucket is configured")
    elif site.state_bucket_env and site.state_prefix:
        _add(
            result,
            "WARN",
            "state-bucket",
            f"set {site.state_bucket_env} before real state sync",
        )
    else:
        _add(result, "FAIL", "state-bucket", "state bucket env/prefix is not configured")
    if site.state_prefix:
        _add(result, "OK", "state-prefix", f"prefix={site.state_prefix}")
    else:
        _add(result, "FAIL", "state-prefix", "state prefix is missing")
    _add(
        result,
        "OK",
        "api-cache-control",
        f"cache_control={site.api_cache_control or 'public,max-age=60'}",
    )
    if site.api_s3_prefix:
        _add(result, "OK", "api-s3-prefix", f"prefix={site.api_s3_prefix}")
    else:
        _add(result, "FAIL", "api-s3-prefix", "API S3 prefix is missing")
    if site.api_invalidation_paths:
        _add(result, "OK", "api-invalidation-paths", ",".join(site.api_invalidation_paths))
    else:
        _add(result, "WARN", "api-invalidation-paths", "no API invalidation paths configured")


def _check_local_state(result: PreflightResult, *, root: Path, site_key: str) -> None:
    for rel in STATE_SYNC_PATHS:
        path = root / rel
        if path.exists():
            _add(result, "OK", rel, f"{path} exists")
        else:
            _add(result, "WARN", rel, f"{path} is missing; state-pull or first setup may create it")
    feed_state = root / "data" / "state" / "feeds" / "global"
    due = root / "data" / "state" / "due" / "global"
    if feed_state.exists():
        _add(result, "OK", "global-feed-state", f"{feed_state} exists")
    else:
        _add(result, "WARN", "global-feed-state", f"{feed_state} is missing")
    if due.exists():
        _add(result, "OK", "global-due-queue", f"{due} exists")
    else:
        _add(result, "WARN", "global-due-queue", f"{due} is missing")
    cursor = api_export_state_path(site_key, root=root)
    if cursor.exists():
        _add(result, "OK", "api-export-cursor", f"{cursor} exists")
    else:
        _add(
            result,
            "WARN",
            "api-export-cursor",
            f"{cursor} is missing; run make api-export-seed SITE={site_key}",
        )
    last_pull = read_state_sync_last_pull(root=root)
    if last_pull:
        _add(result, "OK", "state-last-pull", "state sync last_pull metadata exists")
    else:
        _add(result, "WARN", "state-last-pull", "state sync last_pull metadata is missing")


def _check_pending_manifest(result: PreflightResult, *, root: Path, site_key: str) -> None:
    path = api_export_pending_manifest_path(site_key, root=root)
    manifest, error = _load_manifest(path)
    if error:
        _add(result, "FAIL", "pending-manifest", f"{path} is invalid JSON: {error}")
        return
    if manifest is None:
        _add(result, "OK", "pending-manifest", "no pending manifest file")
        return
    status = str(manifest.get("status") or "pending").strip().lower()
    if status in {"pending", "noop"}:
        _add(result, "WARN", "pending-manifest", f"status={status}; deploy/commit may remain")
    elif status in {"committed", "aborted"}:
        _add(result, "OK", "pending-manifest", f"status={status}")
    else:
        _add(result, "FAIL", "pending-manifest", f"unsupported status={status}")
    files = manifest.get("files", []) if isinstance(manifest, dict) else []
    if status in {"pending", "noop"}:
        for item in files or []:
            if not isinstance(item, dict):
                _add(result, "FAIL", "pending-file", "manifest file entry is not an object")
                continue
            rel = str(item.get("local_path") or "").strip()
            if not rel:
                _add(result, "FAIL", "pending-file", "manifest file entry missing local_path")
                continue
            local_path = root / rel
            if local_path.exists():
                _add(result, "OK", "pending-file", f"{local_path} exists")
            else:
                _add(result, "FAIL", "pending-file", f"{local_path} is missing")


def _check_api_files(result: PreflightResult, *, root: Path, site_key: str) -> None:
    path = root / "site" / "static" / "api" / site_key
    if path.exists():
        _add(result, "OK", "site-api-dir", f"{path} exists")
    else:
        _add(result, "WARN", "site-api-dir", f"{path} is missing until API export runs")


def _check_deploy_config(result: PreflightResult, *, root: Path, site_key: str) -> None:
    site = load_site(site_key, root=root)
    bucket = os.getenv(f"S3_BUCKET_{site_key.upper()}") or site.bucket
    if bucket:
        _add(result, "OK", "deploy-bucket", f"deploy bucket={bucket}")
        _add(
            result,
            "OK",
            "deploy-prefix",
            f"deploy-api target=s3://{bucket}/{site.api_s3_prefix}",
        )
    else:
        _add(result, "WARN", "deploy-bucket", "AWS deployment is unconfigured")
    _add(result, "OK", "deploy-dry-run", "deploy-api supports DRY_RUN=1")


def _warn_or_fail(strict: bool) -> str:
    return "FAIL" if strict else "WARN"


def _check_aws_config(
    result: PreflightResult, *, root: Path, site_key: str, strict: bool = False
) -> None:
    _ = root
    site = load_site(site_key, root=root)
    role = str(os.getenv("PODRIN_AWS_ROLE_ARN") or "").strip()
    region = str(os.getenv("PODRIN_AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "").strip()
    state_bucket = str(os.getenv(site.state_bucket_env or "PODRIN_STATE_BUCKET") or "").strip()
    state_prefix = str(os.getenv("PODRIN_STATE_PREFIX") or site.state_prefix or "echopress").strip()
    if role:
        if re.match(r"^arn:aws:iam::\d{12}:role/[A-Za-z0-9+=,.@_/-]+$", role):
            _add(result, "OK", "aws-role-arn", "PODRIN_AWS_ROLE_ARN is syntactically valid")
        else:
            _add(result, "FAIL", "aws-role-arn", "PODRIN_AWS_ROLE_ARN is not a valid IAM role ARN")
    else:
        _add(result, _warn_or_fail(strict), "aws-role-arn", "set PODRIN_AWS_ROLE_ARN for CI")
    if region:
        _add(result, "OK", "aws-region", f"region={region}")
    else:
        _add(result, _warn_or_fail(strict), "aws-region", "set PODRIN_AWS_REGION")
    if state_bucket:
        _add(result, "OK", "aws-state-bucket", f"state_bucket={state_bucket}")
    else:
        _add(result, _warn_or_fail(strict), "aws-state-bucket", "set PODRIN_STATE_BUCKET")
    if state_prefix:
        _add(result, "OK", "aws-state-prefix", f"state_prefix={state_prefix}")
    else:
        _add(result, "FAIL", "aws-state-prefix", "state prefix is missing")
    if site.bucket:
        _add(result, "OK", "aws-site-bucket", f"site_bucket={site.bucket}")
    else:
        _add(result, _warn_or_fail(strict), "aws-site-bucket", "site bucket is missing")
    if state_bucket and site.bucket and state_bucket != site.bucket:
        _add(result, "OK", "aws-bucket-separation", "state bucket and site bucket are separate")
    elif state_bucket and site.bucket:
        _add(result, "WARN", "aws-bucket-separation", "state bucket equals site bucket")
    dist_env = site.cloudfront_distribution_env
    dist_id = str(os.getenv(dist_env or "") or "").strip()
    if dist_id:
        _add(result, "OK", "cloudfront-distribution", f"{dist_env} is set")
    else:
        _add(result, "WARN", "cloudfront-distribution", f"set {dist_env} to enable invalidation")
    if os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_SECRET_ACCESS_KEY"):
        _add(
            result,
            "WARN",
            "aws-static-keys",
            "static AWS key env vars are present but not required",
        )
    else:
        _add(result, "OK", "aws-static-keys", "static AWS key env vars are not required")


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _check_workflow_oidc(result: PreflightResult, *, root: Path) -> None:
    workflows = [
        ".github/workflows/se-api-refresh.yml",
        ".github/workflows/se-site-build.yml",
        ".github/workflows/se-media-health-quarterly.yml",
    ]
    for rel in workflows:
        text = _text(root / rel)
        if not text:
            _add(result, "FAIL", f"workflow:{rel}", "workflow file is missing")
            continue
        if "id-token: write" in text and "contents: read" in text:
            _add(result, "OK", f"workflow-oidc:{rel}", "OIDC permissions configured")
        else:
            _add(result, "FAIL", f"workflow-oidc:{rel}", "missing OIDC permissions")
        if "role-to-assume" in text and "vars.PODRIN_AWS_ROLE_ARN" in text:
            _add(result, "OK", f"workflow-role:{rel}", "role-to-assume uses GitHub Variables")
        else:
            _add(result, "FAIL", f"workflow-role:{rel}", "missing OIDC role-to-assume")
        if "AWS_ACCESS_KEY_ID" in text or "AWS_SECRET_ACCESS_KEY" in text or "secrets." in text:
            _add(result, "FAIL", f"workflow-static-keys:{rel}", "static AWS secret surface found")
        else:
            _add(result, "OK", f"workflow-static-keys:{rel}", "no static AWS keys")
        if "group: podrin-se-state" in text:
            _add(result, "OK", f"workflow-concurrency:{rel}", "SE state concurrency configured")
        else:
            _add(result, "FAIL", f"workflow-concurrency:{rel}", "missing SE concurrency group")


def _check_workflow_order(result: PreflightResult, *, root: Path) -> None:
    api = _text(root / ".github/workflows/se-api-refresh.yml")
    try:
        order = [
            "make state-pull SITE=se",
            "make preflight SITE=se",
            "make api-refresh SITE=se",
            "make state-push SITE=se",
        ]
        positions = [api.index(item) for item in order]
        assert positions == sorted(positions)
        _add(result, "OK", "workflow-order:se-api-refresh", "safe API refresh order")
    except Exception:
        _add(result, "FAIL", "workflow-order:se-api-refresh", "API refresh order is unsafe")
    media = _text(root / ".github/workflows/se-media-health-quarterly.yml")
    try:
        order = [
            "make state-pull SITE=se",
            "make preflight SITE=se",
            "make media-health-quarterly SITE=se",
            "make state-push SITE=se",
        ]
        positions = [media.index(item) for item in order]
        assert positions == sorted(positions)
        if "make deploy" in media or "deploy-api" in media:
            raise AssertionError("media health workflow deploys")
        _add(result, "OK", "workflow-order:se-media-health", "media health order without deploy")
    except Exception:
        _add(result, "FAIL", "workflow-order:se-media-health", "media workflow order is unsafe")
    site_build = _text(root / ".github/workflows/se-site-build.yml")
    try:
        order = [
            "make state-pull SITE=se",
            "make preflight SITE=se",
            "make static-refresh SITE=se",
            "make state-push SITE=se",
        ]
        positions = [site_build.index(item) for item in order]
        assert positions == sorted(positions)
        _add(result, "OK", "workflow-order:se-site-build", "safe static refresh order")
    except Exception:
        _add(result, "FAIL", "workflow-order:se-site-build", "site build workflow order is unsafe")


def _check_workflow_triggers(result: PreflightResult, *, root: Path) -> None:
    workflows = [
        ".github/workflows/se-api-refresh.yml",
        ".github/workflows/se-site-build.yml",
        ".github/workflows/se-media-health-quarterly.yml",
    ]
    for rel in workflows:
        text = _text(root / rel)
        if (
            "workflow_dispatch:" in text
            and "\n  schedule:" not in text
            and "\n  push:" not in text
            and "\n  pull_request:" not in text
        ):
            _add(result, "OK", f"workflow-paused:{rel}", "manual dispatch only")
        else:
            _add(result, "FAIL", f"workflow-paused:{rel}", "automatic CI trigger is active")


def _check_hugo_minify(result: PreflightResult, *, root: Path) -> None:
    makefile = _text(root / "Makefile")
    try:
        build_section = makefile.split("\nbuild:", 1)[1].split("\nbuild-dev:", 1)[0]
    except IndexError:
        _add(result, "FAIL", "hugo-minify", "Makefile build target is missing")
        return
    if "--minify" in build_section:
        _add(result, "OK", "hugo-minify", "make build uses --minify")
    else:
        _add(result, "FAIL", "hugo-minify", "make build does not use --minify")
    site_build = _text(root / ".github/workflows/se-site-build.yml")
    if (
        "make static-refresh SITE=se" in site_build or "make build SITE=se" in site_build
    ) and "hugo -s site" not in site_build:
        _add(result, "OK", "workflow-build-target", "site build uses Makefile build path")
    else:
        _add(result, "FAIL", "workflow-build-target", "site build bypasses make build")


def _check_plan_builders(result: PreflightResult, *, root: Path, site_key: str) -> None:
    _ = root
    try:
        from .deploy_api import build_deploy_api_changed_plan, build_deploy_api_full_plan

        changed = build_deploy_api_changed_plan(site=site_key, dry_run=True)
        full = build_deploy_api_full_plan(site=site_key, dry_run=True)
        mirror = build_deploy_api_full_plan(site=site_key, dry_run=True, mirror=True)
        if changed.destination.endswith(f"/{load_site(site_key).api_s3_prefix}"):
            _add(result, "OK", "deploy-api-changed-plan", changed.destination)
        else:
            _add(result, "FAIL", "deploy-api-changed-plan", changed.destination)
        if (
            "--delete" not in full.command
            and "--delete" in mirror.command
            and full.destination.endswith(f"/{load_site(site_key).api_s3_prefix}")
        ):
            _add(result, "OK", "deploy-api-full-plan", "full deploy is delete-free by default")
        else:
            _add(result, "FAIL", "deploy-api-full-plan", "full deploy plan is not API-scoped")
    except (Exception, SystemExit) as exc:
        _add(result, "FAIL", "deploy-api-plan", str(exc))
    try:
        from .state_sync import build_state_sync_plan

        state_plan = build_state_sync_plan("push", site=site_key, dry_run=True)
        if all("s3://" in mapping.remote_uri for mapping in state_plan.mappings):
            _add(result, "OK", "state-push-plan", "state push dry-run plan builds")
        else:
            _add(result, "FAIL", "state-push-plan", "state push plan is invalid")
    except (Exception, SystemExit) as exc:
        _add(result, "FAIL", "state-push-plan", str(exc))
    try:
        from .deploy_api import build_invalidate_api_plan

        plan = build_invalidate_api_plan(site=site_key, dry_run=True)
        expected = load_site(site_key).api_invalidation_paths
        if plan.paths == expected:
            _add(result, "OK", "invalidate-api-plan", ",".join(plan.paths))
        else:
            _add(result, "FAIL", "invalidate-api-plan", f"paths={plan.paths}")
    except (Exception, SystemExit) as exc:
        _add(result, "FAIL", "invalidate-api-plan", str(exc))


def _check_no_db_surface(result: PreflightResult, *, root: Path) -> None:
    forbidden = ("-" + "-db", "D" + "B=", "echo" + "press.db", "sql" + "ite")
    hits: list[str] = []
    for rel in NORMAL_SURFACE_FILES:
        path = root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            if needle in text:
                hits.append(f"{rel}:{needle}")
    if hits:
        _add(result, "FAIL", "normal-drift-db-surface", ", ".join(hits[:10]))
    else:
        _add(result, "OK", "normal-drift-db-surface", "normal drift surface is clear")


def run_preflight(
    site: str = "se",
    *,
    root: Path | None = None,
    aws_config: bool = False,
    strict: bool = False,
) -> PreflightResult:
    if root is None:
        load_settings()
    root_path = (root or Path.cwd()).resolve()
    site_key = site_key_from_args(site)
    result = PreflightResult(site_key=site_key)
    _check_site_config(result, root=root_path, site_key=site_key)
    _check_local_state(result, root=root_path, site_key=site_key)
    _check_pending_manifest(result, root=root_path, site_key=site_key)
    _check_api_files(result, root=root_path, site_key=site_key)
    _check_deploy_config(result, root=root_path, site_key=site_key)
    if aws_config:
        _check_aws_config(result, root=root_path, site_key=site_key, strict=strict)
    _check_no_db_surface(result, root=root_path)
    return result


def run_production_check(
    site: str = "se", *, root: Path | None = None, strict: bool = False
) -> PreflightResult:
    root_path = (root or Path.cwd()).resolve()
    site_key = site_key_from_args(site)
    result = run_preflight(site_key, root=root_path, aws_config=True, strict=strict)
    _check_workflow_oidc(result, root=root_path)
    _check_workflow_triggers(result, root=root_path)
    _check_workflow_order(result, root=root_path)
    _check_hugo_minify(result, root=root_path)
    if load_site(site_key, root=root_path).bucket:
        _check_plan_builders(result, root=root_path, site_key=site_key)
    else:
        _add(result, "WARN", "deploy-plans", "skipping AWS plans until a bucket is set")
    return result


def print_preflight_result(result: PreflightResult) -> None:
    print(f"[preflight] site={result.site_key}")
    for check in result.checks:
        print(f"[preflight] {check.status} {check.name}: {check.message}")
    ok = sum(1 for check in result.checks if check.status == "OK")
    warn = sum(1 for check in result.checks if check.status == "WARN")
    fail = sum(1 for check in result.checks if check.status == "FAIL")
    print(f"[preflight] summary ok={ok} warn={warn} fail={fail}")
