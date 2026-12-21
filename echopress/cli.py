from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from .charts import update_charts
from .episodes_md import generate_episodes_markdown
from .feeds import bootstrap_due_queue, ingest_due_feeds, update_feeds_from_charts
from .genres import generate_genre_pages
from .markdown_gen import generate_markdown
from .pod_pages import generate_podcast_pages
from .sites import site_key_from_args


def build_site() -> None:
    subprocess.run(["hugo", "-s", "site", "--minify"], check=True)


def deploy(
    *,
    site: str | None = None,
    country: str | None = None,
    mirror: bool = False,
    changed: bool = False,
    dry_run: bool = False,
) -> None:
    from .deploy_site import deploy_site

    site_key = site_key_from_args(site, country)
    if not dry_run and not changed and not (Path("site") / "public").exists():
        build_site()
    mode = "changed" if changed else "full"
    plan = deploy_site(site=site_key, dry_run=dry_run, mode=mode, mirror=mirror)
    print(
        f"[deploy-site] mode={plan.mode} site={plan.site_key} "
        f"files={len(plan.commands)} dest={plan.destination}"
    )


def _add_site_args(parser: argparse.ArgumentParser, *, default: str = "se") -> None:
    parser.add_argument("--site", default=None, help="Site key, for example se")
    parser.add_argument("--country", default=default, help="Alias for --site")


def _site(args: argparse.Namespace) -> str:
    return site_key_from_args(getattr(args, "site", None), getattr(args, "country", None))


def _print_bootstrap_result(label: str, site_key: str, res) -> None:
    msg = (
        f"[feeds] {label} site={site_key} considered={res.considered} "
        f"scheduled={res.scheduled} skipped={res.skipped} "
        f"scanned_memberships={res.scanned_memberships} "
        f"feed_states_created={res.feed_states_created} "
        f"due_entries_added={res.due_entries_added} "
        f"skipped_existing_state={res.skipped_existing_state} "
        f"skipped_unresolved={res.skipped_unresolved}"
    )
    if res.transitional_fallback:
        msg += " transitional_fallback=1"
    print(msg)


def _chart_update_scope(site_key: str) -> tuple[bool, list[str], list[str], list[str]]:
    path = Path("data") / "state" / "runs" / "sites" / site_key / "chart_update.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        raise SystemExit(
            f"No scoped chart update manifest found for site={site_key}; "
            "run discover-partial or archive-update-partial first"
        )
    if not data.get("scoped"):
        raise SystemExit(
            f"Chart update manifest is not scoped for site={site_key}; "
            "run discover-partial or archive-update-partial first"
        )
    changed = bool(data.get("changed"))
    category_paths = [
        str(item)
        for item in (data.get("changed_category_paths") or data.get("touched_category_paths") or [])
        if str(item).strip()
    ]
    if category_paths:
        genres = [item for item in category_paths if "/" not in item.strip("/")]
        subgenres = [item for item in category_paths if "/" in item.strip("/")]
    else:
        genres = [
            str(item)
            for item in (data.get("changed_genres") or data.get("touched_genres") or [])
            if str(item).strip()
        ]
        subgenres = []
    podcast_ids = [str(item) for item in data.get("touched_podcast_ids", []) if str(item).strip()]
    return changed, genres, subgenres, podcast_ids


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser("echopress")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("markdown")
    sub.add_parser("build")
    sub.add_parser("review")
    sub.add_parser("all")
    sub.add_parser("slugs")

    transcribe_p = sub.add_parser("transcribe")
    transcribe_p.add_argument("--rss-url", default=None)
    transcribe_p.add_argument("--out-dir", default=None)

    deploy_p = sub.add_parser("deploy")
    _add_site_args(deploy_p, default=None)
    deploy_p.add_argument("--mirror", action="store_true")
    deploy_p.add_argument("--changed", action="store_true")
    deploy_p.add_argument("--dry-run", action="store_true")

    deploy_api_p = sub.add_parser("deploy-api")
    _add_site_args(deploy_api_p, default=None)
    deploy_api_p.add_argument("--dry-run", action="store_true")
    deploy_api_p.add_argument("--mirror", action="store_true")
    deploy_api_mode = deploy_api_p.add_mutually_exclusive_group()
    deploy_api_mode.add_argument("--changed", action="store_true")
    deploy_api_mode.add_argument("--full", action="store_true")

    invalidate_api_p = sub.add_parser("invalidate-api")
    _add_site_args(invalidate_api_p, default=None)
    invalidate_api_p.add_argument("--dry-run", action="store_true")

    state_p = sub.add_parser("state")
    state_sub = state_p.add_subparsers(dest="state_cmd", required=True)
    for name in ("pull", "push", "plan"):
        state_cmd = state_sub.add_parser(name)
        _add_site_args(state_cmd, default=None)
        state_cmd.add_argument("--dry-run", action="store_true")
        state_cmd.add_argument("--mirror", action="store_true")

    ops_p = sub.add_parser("ops")
    ops_sub = ops_p.add_subparsers(dest="ops_cmd", required=True)
    ops_preflight = ops_sub.add_parser("preflight")
    _add_site_args(ops_preflight, default=None)
    ops_preflight.add_argument("--aws-config", action="store_true")
    ops_preflight.add_argument("--strict", action="store_true")
    ops_production = ops_sub.add_parser("production-check")
    _add_site_args(ops_production, default=None)
    ops_production.add_argument("--strict", action="store_true")
    ops_local_report = ops_sub.add_parser("local-scale-report")
    _add_site_args(ops_local_report, default=None)
    ops_local_report.add_argument("--run-id", default=None)
    ops_local_report.add_argument("--started-at", default=None)
    ops_local_report.add_argument("--finished-at", default=None)
    ops_local_report.add_argument("--chart-limit", type=int, default=100)
    ops_local_report.add_argument("--genre-limit", type=int, default=100)
    ops_local_report.add_argument("--batch-limit", type=int, default=500)
    ops_local_report.add_argument("--hugo-build-seconds", type=float, default=0.0)
    ops_local_report.add_argument("--hugo-build-failed", action="store_true")
    ops_local_compare = ops_sub.add_parser("local-scale-compare")
    _add_site_args(ops_local_compare, default=None)
    ops_local_check = ops_sub.add_parser("local-scale-check")
    _add_site_args(ops_local_check, default=None)

    media_p = sub.add_parser("media")
    media_sub = media_p.add_subparsers(dest="media_cmd", required=True)
    media_health = media_sub.add_parser("health")
    _add_site_args(media_health)
    media_health.add_argument("--limit", type=int, default=500)
    media_health.add_argument("--podcast-uid", default=None)
    media_health.add_argument("--quarterly", action="store_true")
    media_health.add_argument("--smoke", action="store_true")
    media_health.add_argument("--allow-network", action="store_true")
    media_health_mode = media_health.add_mutually_exclusive_group()
    media_health_mode.add_argument("--dry-run", action="store_true")
    media_health_mode.add_argument("--apply", action="store_true")

    charts_p = sub.add_parser("charts")
    _add_site_args(charts_p)
    charts_p.add_argument("--limit", type=int, default=10)
    charts_p.add_argument("--genre-limit", type=int, default=10)
    charts_p.add_argument("--genre", action="append", default=[])
    charts_p.add_argument("--subgenre", action="append", default=[])
    charts_p.add_argument("--include-subgenres", action="store_true")
    charts_p.add_argument("--merge-existing", action="store_true")

    discover_p = sub.add_parser("discover")
    _add_site_args(discover_p)
    discover_p.add_argument("--limit", type=int, default=10)
    discover_p.add_argument("--genre-limit", type=int, default=10)
    discover_p.add_argument("--genre", action="append", default=[])
    discover_p.add_argument("--subgenre", action="append", default=[])
    discover_p.add_argument("--include-subgenres", action="store_true")
    discover_p.add_argument("--merge-existing", action="store_true")

    taxonomy_p = sub.add_parser("taxonomy")
    taxonomy_sub = taxonomy_p.add_subparsers(dest="taxonomy_cmd", required=True)
    taxonomy_sub.add_parser("fetch-apple-genres")

    feeds_p = sub.add_parser("feeds")
    feeds_sub = feeds_p.add_subparsers(dest="feeds_cmd", required=True)
    feeds_bootstrap = feeds_sub.add_parser("bootstrap-due")
    _add_site_args(feeds_bootstrap)
    feeds_bootstrap.add_argument("--limit", type=int, default=10000)
    feeds_bootstrap.add_argument("--if-needed", action="store_true")
    feeds_ingest_nested = feeds_sub.add_parser("ingest")
    _add_site_args(feeds_ingest_nested)
    feeds_ingest_nested.add_argument("--per-podcast", type=int, default=3)
    feeds_ingest_nested.add_argument("--batch-limit", type=int, default=500)
    feeds_scan = feeds_sub.add_parser("scan")
    _add_site_args(feeds_scan)
    feeds_scan.add_argument("--per-podcast", type=int, default=3)
    feeds_scan.add_argument("--batch-limit", type=int, default=0)
    feeds_sub.add_parser("due-stats")
    feeds_compact = feeds_sub.add_parser("due-compact")
    feeds_compact.add_argument("--before", default=None)
    feeds_compact.add_argument("--dry-run", action="store_true")
    feeds_compact.add_argument("--delete-empty-files", action="store_true")

    feeds_ingest_p = sub.add_parser("feeds-ingest")
    _add_site_args(feeds_ingest_p)
    feeds_ingest_p.add_argument("--per-podcast", type=int, default=3)
    feeds_ingest_p.add_argument("--batch-limit", type=int, default=500)

    feeds_bootstrap_p = sub.add_parser("feeds-bootstrap-due")
    _add_site_args(feeds_bootstrap_p)
    feeds_bootstrap_p.add_argument("--limit", type=int, default=10000)

    feeds_bootstrap_needed_p = sub.add_parser("feeds-bootstrap-due-if-needed")
    _add_site_args(feeds_bootstrap_needed_p)
    feeds_bootstrap_needed_p.add_argument("--limit", type=int, default=10000)

    sub.add_parser("feeds-due-stats")
    feeds_due_compact_p = sub.add_parser("feeds-due-compact")
    feeds_due_compact_p.add_argument("--before", default=None)
    feeds_due_compact_p.add_argument("--dry-run", action="store_true")
    feeds_due_compact_p.add_argument("--delete-empty-files", action="store_true")

    epmd_p = sub.add_parser("episodes-md")
    _add_site_args(epmd_p)
    epmd_p.add_argument("--per-podcast", type=int, default=2)

    pod_p = sub.add_parser("pod-pages")
    _add_site_args(pod_p)
    pod_p.add_argument("--podcast-id", action="append", default=[])
    pod_p.add_argument("--from-chart-update", action="store_true")

    genre_p = sub.add_parser("genre-pages")
    _add_site_args(genre_p)
    genre_p.add_argument("--genre", action="append", default=[])
    genre_p.add_argument("--subgenre", action="append", default=[])
    genre_p.add_argument("--from-chart-update", action="store_true")

    schedule_p = sub.add_parser("schedule")
    _add_site_args(schedule_p)
    schedule_p.add_argument("--threshold-hours", type=float, default=48.0)
    schedule_p.add_argument("--min-episodes", type=int, default=3)
    schedule_p.add_argument("--write-frequent", action="store_true")
    schedule_p.add_argument("--limit", type=int, default=0)

    run_p = sub.add_parser("run")
    _add_site_args(run_p)
    run_p.add_argument("--limit", type=int, default=10)
    run_p.add_argument("--per-podcast", type=int, default=2)
    run_p.add_argument("--get-top-10-podcast", dest="get_top_10", action="store_true")
    run_p.add_argument("--get-topp-10-poddcast", dest="get_top_10", action="store_true")
    run_p.add_argument("--update-homepage", dest="update_homepage", action="store_true")
    run_p.add_argument("--build-homepage", dest="build_homepage", action="store_true")
    run_p.add_argument("--build-hompage", dest="build_homepage", action="store_true")
    run_p.add_argument("--deploy-to-s3", dest="deploy_to_s3", action="store_true")
    run_p.add_argument("--update-feeds", dest="update_feeds", action="store_true")
    run_p.add_argument("--build-episodes", dest="build_episodes", action="store_true")
    run_p.add_argument("--build-reviews", dest="build_reviews", action="store_true")
    run_p.add_argument("--deploy-reviews", dest="deploy_reviews", action="store_true")
    run_p.add_argument("--build--reviews", dest="build_reviews", action="store_true")
    run_p.add_argument("--deploy--reviews", dest="deploy_reviews", action="store_true")

    archive = sub.add_parser("archive")
    archive_sub = archive.add_subparsers(dest="archive_cmd", required=True)
    archive_update = archive_sub.add_parser("update")
    _add_site_args(archive_update)
    archive_update.add_argument("--limit", type=int, default=100)
    archive_update.add_argument("--genre-limit", type=int, default=10)
    archive_update.add_argument("--per-podcast", type=int, default=0)
    archive_update.add_argument("--run-id", default=None)
    archive_update.add_argument("--raw-retention", type=int, default=10)
    archive_update.add_argument("--no-fetch", action="store_true")
    archive_update.add_argument("--genre", action="append", default=[])
    archive_update.add_argument("--subgenre", action="append", default=[])
    archive_update.add_argument("--include-subgenres", action="store_true")
    archive_update.add_argument("--merge-existing", action="store_true")

    current = sub.add_parser("current")
    current_sub = current.add_subparsers(dest="current_cmd", required=True)
    current_export = current_sub.add_parser("export")
    _add_site_args(current_export)
    current_export.add_argument("--no-clean", action="store_true")
    current_export.add_argument("--genre", action="append", default=[])
    current_export.add_argument("--subgenre", action="append", default=[])
    current_export.add_argument("--podcast-id", action="append", default=[])
    current_export.add_argument("--from-chart-update", action="store_true")

    api = sub.add_parser("api")
    api_sub = api.add_subparsers(dest="api_cmd", required=True)
    api_export = api_sub.add_parser("export")
    api_export.add_argument("export_action", nargs="?", choices=["commit", "abort"])
    _add_site_args(api_export)
    api_export.add_argument("--dirty-from", choices=["latest"], default=None)
    api_export.add_argument("--dirty-since-last-success", action="store_true")
    api_export.add_argument("--stage", action="store_true")
    api_export.add_argument("--seed", action="store_true")
    api_export.add_argument("--podcast-uid", action="append", default=[])
    api_export.add_argument("--all", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "archive" and args.archive_cmd == "update":
        from .archive import update_archive

        site_key = _site(args)
        res = update_archive(
            country=site_key,
            chart_limit=args.limit,
            genre_limit=args.genre_limit,
            per_podcast=args.per_podcast,
            run_id=args.run_id,
            raw_retention=args.raw_retention,
            fetch=not bool(args.no_fetch),
            genres=args.genre or None,
            subgenres=args.subgenre or None,
            include_subgenres=bool(args.include_subgenres),
            merge_existing=bool(args.merge_existing),
        )
        summary: dict[str, int] = {}
        for entry in res.entries:
            summary[entry.status] = summary.get(entry.status, 0) + 1
        parts = ", ".join(f"{k}={v}" for k, v in sorted(summary.items()))
        print(
            f"[archive] site={site_key} run={res.run_id} entries={len(res.entries)} "
            f"({parts}) changes={res.change_log}"
        )
        for err in res.errors:
            print(f"[archive] warning: {err.get('step')}: {err.get('error')}")
        return

    if args.cmd == "current" and args.current_cmd == "export":
        from .archive import export_current

        site_key = _site(args)
        genres = args.genre or None
        subgenres = args.subgenre or None
        podcast_ids = args.podcast_id or None
        clean = not bool(args.no_clean)
        if args.from_chart_update:
            changed, scoped_genres, scoped_subgenres, scoped_podcast_ids = _chart_update_scope(
                site_key
            )
            genres = scoped_genres
            subgenres = scoped_subgenres
            podcast_ids = scoped_podcast_ids
            clean = False
            if not changed:
                genres = []
                subgenres = []
                podcast_ids = []
        res = export_current(
            country=site_key,
            clean=clean,
            genres=genres,
            subgenres=subgenres,
            podcast_ids=podcast_ids,
        )
        print(
            f"[current] exported site={site_key} charts={res.charts} "
            f"genres={res.genres} subgenres={res.subgenres} podcasts={res.podcasts}"
        )
        return

    if args.cmd == "taxonomy" and args.taxonomy_cmd == "fetch-apple-genres":
        from .taxonomy import write_taxonomy_documents

        taxonomy_path, labels_path = write_taxonomy_documents()
        print(f"[taxonomy] wrote {taxonomy_path} and {labels_path}")
        return

    if args.cmd == "api" and args.api_cmd == "export":
        from .api_export import abort_api_export, commit_api_export, export_api_for_podcasts

        site_key = _site(args)
        if args.export_action == "commit":
            res = commit_api_export(site_key)
            msg = f"[api] commit site={site_key}"
            if res.state_path:
                msg += f" cursor={res.state_path}"
            if res.manifest_path:
                msg += f" manifest={res.manifest_path}"
            if res.message:
                msg += f" message={res.message}"
                print(res.message)
            print(msg)
            return
        if args.export_action == "abort":
            res = abort_api_export(site_key)
            msg = f"[api] abort site={site_key}"
            if res.manifest_path:
                msg += f" manifest={res.manifest_path}"
            if res.message:
                msg += f" message={res.message}"
                print(res.message)
            print(msg)
            return
        res = export_api_for_podcasts(
            site_key,
            dirty_from=args.dirty_from,
            dirty_since_last_success=bool(args.dirty_since_last_success),
            seed=bool(args.seed),
            stage=bool(args.stage),
            podcast_uids=args.podcast_uid,
            all_podcasts=bool(
                args.all
                or (
                    not args.dirty_from
                    and not args.dirty_since_last_success
                    and not args.seed
                    and not args.stage
                    and not args.podcast_uid
                )
            ),
        )
        msg = f"[api] exported site={site_key} podcasts={res.podcasts}"
        if res.state_path:
            msg += f" cursor={res.state_path}"
        if res.manifest_path:
            msg += f" manifest={res.manifest_path}"
        if res.message:
            msg += f" message={res.message}"
            print(res.message)
        print(msg)
        return

    if args.cmd == "state":
        from .state_sync import run_state_sync

        run_state_sync(
            args.state_cmd,
            site=_site(args),
            dry_run=bool(args.dry_run),
            mirror=bool(args.mirror),
        )
        return

    if args.cmd == "ops" and args.ops_cmd == "preflight":
        from .preflight import print_preflight_result, run_preflight

        result = run_preflight(
            site=_site(args),
            aws_config=bool(args.aws_config),
            strict=bool(args.strict),
        )
        print_preflight_result(result)
        if result.failed:
            raise SystemExit(1)
        return

    if args.cmd == "ops" and args.ops_cmd == "production-check":
        from .preflight import print_preflight_result, run_production_check

        result = run_production_check(site=_site(args), strict=bool(args.strict))
        print_preflight_result(result)
        if result.failed:
            raise SystemExit(1)
        return

    if args.cmd == "ops" and args.ops_cmd == "local-scale-report":
        from .local_scale import print_local_scale_result, write_local_scale_report

        result = write_local_scale_report(
            site_key=_site(args),
            run_id=args.run_id,
            started_at=args.started_at,
            finished_at=args.finished_at,
            chart_limit=args.chart_limit,
            genre_limit=args.genre_limit,
            batch_limit=args.batch_limit,
            hugo_build_ok=not bool(args.hugo_build_failed),
            hugo_build_seconds=args.hugo_build_seconds,
        )
        print_local_scale_result(result)
        if result.failed:
            raise SystemExit(1)
        return

    if args.cmd == "ops" and args.ops_cmd == "local-scale-compare":
        from .local_scale import compare_local_scale_reports, print_local_scale_result

        result = compare_local_scale_reports(site_key=_site(args))
        print_local_scale_result(result)
        if result.failed:
            raise SystemExit(1)
        return

    if args.cmd == "ops" and args.ops_cmd == "local-scale-check":
        from .local_scale import check_local_scale_invariants, print_local_scale_result

        result = check_local_scale_invariants(site_key=_site(args))
        print_local_scale_result(result)
        if result.failed:
            raise SystemExit(1)
        return

    if args.cmd == "media" and args.media_cmd == "health":
        from .media_health import MediaHealthPolicy, run_media_health

        site_key = _site(args)
        apply_changes = bool(args.apply)
        if args.smoke and not args.allow_network:
            raise SystemExit("media health --smoke requires --allow-network")
        dry_run = bool(args.dry_run or (not args.apply and not args.smoke))
        policy = MediaHealthPolicy(max_episodes=2) if args.smoke else None
        limit = min(int(args.limit or 0), 5) if args.smoke and not args.podcast_uid else args.limit
        res = run_media_health(
            site_key=site_key,
            podcast_uid=args.podcast_uid,
            limit=limit,
            quarterly=bool(args.quarterly),
            dry_run=dry_run,
            apply=apply_changes,
            policy=policy,
        )
        msg = (
            f"[media-health] site={site_key} run={res.run_id} "
            f"dry_run={int(res.dry_run)} apply={int(res.apply)} "
            f"podcasts_selected={res.summary['podcasts_selected']} "
            f"podcasts_checked={res.summary['podcasts_checked']} "
            f"episodes_checked={res.summary['episodes_checked']} "
            f"audio_ok={res.summary['audio_ok']} "
            f"audio_failed={res.summary['audio_failed']} "
            f"audio_transient={res.summary['audio_transient']} "
            f"feed_ok={res.summary['feed_ok']} feed_failed={res.summary['feed_failed']} "
            f"marked_degraded={res.summary['marked_degraded']} "
            f"marked_retired_candidate={res.summary['marked_retired_candidate']}"
        )
        if res.changes_path:
            msg += f" changes={res.changes_path}"
        print(msg)
        return

    if args.cmd in ("charts", "discover"):
        site_key = _site(args)
        result = update_charts(
            country=site_key,
            limit=args.limit,
            genre_limit=args.genre_limit,
            genres=args.genre or None,
            subgenres=args.subgenre or None,
            include_subgenres=bool(args.include_subgenres),
            merge_existing=bool(args.merge_existing),
        )
        genres = ",".join(result.changed_genres) if result.changed_genres else "-"
        categories = (
            ",".join(result.changed_category_paths) if result.changed_category_paths else "-"
        )
        print(
            f"[charts] site={site_key} changed={int(result.changed)} "
            f"touched_genres={len(result.touched_genres)} "
            f"changed_genres={genres} changed_categories={categories}"
        )
    elif args.cmd == "feeds":
        site_key = _site(args)
        if args.feeds_cmd == "bootstrap-due":
            res = bootstrap_due_queue(
                site_key=site_key,
                limit=args.limit,
                if_needed=bool(args.if_needed),
            )
            label = "bootstrap-due-if-needed" if args.if_needed else "bootstrap-due"
            _print_bootstrap_result(label, site_key, res)
        elif args.feeds_cmd == "ingest":
            res = ingest_due_feeds(
                batch_limit=args.batch_limit,
                per_podcast=args.per_podcast,
            )
            print(f"[feeds] ingest run={res['run_id']} changes={res['change_log']}")
        elif args.feeds_cmd == "scan":
            update_feeds_from_charts(
                country=site_key,
                per_podcast=args.per_podcast,
                batch_limit=(args.batch_limit or None),
            )
        elif args.feeds_cmd == "due-stats":
            from .file_state import due_queue_stats

            stats = due_queue_stats()
            print(
                "[feeds] due-stats "
                f"total_rows={stats['total_rows']} due_rows={stats['due_rows']} "
                f"unique_podcast_uids={stats['unique_podcast_uids']} "
                f"stale_rows={stats['stale_rows']} files={stats['files']} "
                f"first_bucket={stats['first_bucket']} last_bucket={stats['last_bucket']}"
            )
        elif args.feeds_cmd == "due-compact":
            from .file_state import compact_due_queue, parse_datetime

            before = parse_datetime(args.before) if args.before else None
            res = compact_due_queue(
                before=before,
                dry_run=bool(args.dry_run),
                delete_empty_files=bool(args.delete_empty_files),
            )
            print(
                "[feeds] due-compact "
                f"dry_run={int(res['dry_run'])} files_scanned={res['files_scanned']} "
                f"files_changed={res['files_changed']} files_removed={res['files_removed']} "
                f"files_emptied={res['files_emptied']} rows_removed={res['rows_removed']} "
                f"before={res['before']}"
            )
    elif args.cmd == "feeds-bootstrap-due":
        site_key = _site(args)
        res = bootstrap_due_queue(site_key=site_key, limit=args.limit)
        _print_bootstrap_result("bootstrap-due", site_key, res)
    elif args.cmd == "feeds-bootstrap-due-if-needed":
        site_key = _site(args)
        res = bootstrap_due_queue(site_key=site_key, limit=args.limit, if_needed=True)
        _print_bootstrap_result("bootstrap-due-if-needed", site_key, res)
    elif args.cmd == "feeds-ingest":
        res = ingest_due_feeds(
            batch_limit=args.batch_limit,
            per_podcast=args.per_podcast,
        )
        print(f"[feeds] ingest run={res['run_id']} changes={res['change_log']}")
    elif args.cmd == "feeds-due-stats":
        from .file_state import due_queue_stats

        stats = due_queue_stats()
        print(
            "[feeds] due-stats "
            f"total_rows={stats['total_rows']} due_rows={stats['due_rows']} "
            f"unique_podcast_uids={stats['unique_podcast_uids']} "
            f"stale_rows={stats['stale_rows']} files={stats['files']} "
            f"first_bucket={stats['first_bucket']} last_bucket={stats['last_bucket']}"
        )
    elif args.cmd == "feeds-due-compact":
        from .file_state import compact_due_queue, parse_datetime

        before = parse_datetime(args.before) if args.before else None
        res = compact_due_queue(
            before=before,
            dry_run=bool(args.dry_run),
            delete_empty_files=bool(args.delete_empty_files),
        )
        print(
            "[feeds] due-compact "
            f"dry_run={int(res['dry_run'])} files_scanned={res['files_scanned']} "
            f"files_changed={res['files_changed']} files_removed={res['files_removed']} "
            f"files_emptied={res['files_emptied']} rows_removed={res['rows_removed']} "
            f"before={res['before']}"
        )
    elif args.cmd == "episodes-md":
        site_key = _site(args)
        res = generate_episodes_markdown(country=site_key, per_podcast=args.per_podcast)
        if res.total:
            print(
                "[episodes-md] processed "
                f"{res.total} episodes -> {res.written} updated, {res.skipped} unchanged"
            )
    elif args.cmd == "pod-pages":
        site_key = _site(args)
        podcast_ids = args.podcast_id or None
        if args.from_chart_update:
            changed, _, _, scoped_podcast_ids = _chart_update_scope(site_key)
            podcast_ids = scoped_podcast_ids if changed else []
        generate_podcast_pages(country=site_key, podcast_ids=podcast_ids)
    elif args.cmd == "genre-pages":
        site_key = _site(args)
        genres = args.genre or None
        subgenres = args.subgenre or None
        if args.from_chart_update:
            changed, scoped_genres, scoped_subgenres, _ = _chart_update_scope(site_key)
            genres = scoped_genres if changed else []
            subgenres = scoped_subgenres if changed else []
        generate_genre_pages(country=site_key, genres=genres, subgenres=subgenres)
    elif args.cmd == "schedule":
        from .schedule import analyze_country, apply_frequent

        site_key = _site(args)
        items = analyze_country(
            site_key,
            threshold_hours=float(args.threshold_hours),
            min_episodes=int(args.min_episodes),
        )
        items_sorted = sorted(
            items,
            key=lambda x: (
                x.last_pub_hours if x.last_pub_hours is not None else 1e9,
                x.median_interval_hours if x.median_interval_hours is not None else 1e9,
            ),
        )
        print("podcast_id\tname\tlast_pub_h\tmedian_h\trecommend\tgenres")
        for count, item in enumerate(items_sorted):
            if args.limit and count >= args.limit:
                break
            last_h = "" if item.last_pub_hours is None else round(item.last_pub_hours, 1)
            med_h = (
                "" if item.median_interval_hours is None else round(item.median_interval_hours, 1)
            )
            rec = "hourly" if item.recommend_hourly else "weekly"
            print(
                f"{item.podcast_id}\t{item.name}\t{last_h}\t{med_h}\t"
                f"{rec}\t{','.join(item.genres)}"
            )
        if args.write_frequent:
            apply_frequent(site_key, (item for item in items if item.recommend_hourly))
            print(f"Updated site/config/frequent.{site_key}.yml")
    elif args.cmd == "run":
        site_key = _site(args)
        ran_any = False
        if args.get_top_10 or args.update_homepage:
            update_charts(country=site_key, limit=args.limit)
            ran_any = True
        if args.update_homepage:
            generate_podcast_pages(country=site_key)
            generate_genre_pages(country=site_key)
        if args.update_feeds:
            update_feeds_from_charts(country=site_key, per_podcast=args.per_podcast)
            ran_any = True
        if args.build_episodes:
            generate_episodes_markdown(country=site_key, per_podcast=args.per_podcast)
            ran_any = True
        if args.build_reviews:
            from .review import review_all

            review_all()
            generate_episodes_markdown(country=site_key, per_podcast=args.per_podcast)
            ran_any = True
        if args.build_homepage:
            build_site()
            ran_any = True
        if args.deploy_to_s3:
            deploy(site=site_key)
            ran_any = True
        if args.deploy_reviews:
            build_site()
            deploy(site=site_key)
            ran_any = True
        if not ran_any:
            raise SystemExit("No --flags provided. Use --help to see available flags.")
    elif args.cmd == "transcribe":
        from .transcribe import transcribe

        out_dir = Path(args.out_dir).resolve() if args.out_dir else None
        transcribe(rss_url=args.rss_url, out_dir=out_dir)
    elif args.cmd == "review":
        from .review import review_all

        review_all()
    elif args.cmd == "markdown":
        generate_markdown()
    elif args.cmd == "build":
        build_site()
    elif args.cmd == "deploy":
        deploy(
            site=_site(args),
            mirror=bool(args.mirror),
            changed=bool(args.changed),
            dry_run=bool(args.dry_run),
        )
    elif args.cmd == "deploy-api":
        from .deploy_api import deploy_api

        mode = "full" if args.full else "changed"
        plan = deploy_api(
            site=_site(args),
            dry_run=bool(args.dry_run),
            mode=mode,
            mirror=bool(args.mirror),
        )
        print(
            f"[deploy-api] mode={plan.mode} site={plan.site_key} "
            f"source={plan.source} dest={plan.destination}"
        )
    elif args.cmd == "invalidate-api":
        from .deploy_api import invalidate_api

        plan = invalidate_api(site=_site(args), dry_run=bool(args.dry_run))
        print(
            f"[invalidate-api] site={plan.site_key} "
            f"distribution={plan.distribution_id or '(unset)'} "
            f"paths={','.join(plan.paths)}"
        )
    elif args.cmd == "slugs":
        from .slugs import print_slug_report

        print_slug_report(country="se", per_podcast=3)
    elif args.cmd == "all":
        from .review import review_all
        from .transcribe import transcribe

        transcribe()
        review_all()
        generate_markdown()
        build_site()
        deploy(site="se")


if __name__ == "__main__":  # pragma: no cover
    main()
