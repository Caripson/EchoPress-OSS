# GitHub Actions

[CI](../.github/workflows/ci.yml) runs lint, formatting checks, tests and Hugo builds for pushes to main and pull requests. The [Pages workflow](../.github/workflows/pages.yml) deploys the [bounded Swedish demo](pages.md) weekly, on relevant pushes and by manual dispatch.

## Optional AWS workflows

The three SE workflows below are manual only. They are separate from CI and GitHub Pages. Configure your own buckets and a restricted OIDC role before using them.

- `.github/workflows/se-api-refresh.yml` runs the lightweight API refresh through manual dispatch.
- `.github/workflows/se-site-build.yml` runs the heavier static site build through manual dispatch.
- `.github/workflows/se-media-health-quarterly.yml` runs conservative media-health checks through manual dispatch.

All SE workflows use concurrency group `podrin-se-state` so two SE jobs do not push file state at the same time.

The workflows use GitHub OIDC with:

```yaml
permissions:
  contents: read
  id-token: write
```

Configure these GitHub Variables:

- `S3_BUCKET_SE`
- `PODRIN_AWS_ROLE_ARN`
- `PODRIN_AWS_REGION`
- `PODRIN_STATE_BUCKET`
- `PODRIN_STATE_PREFIX` (optional)
- `PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE` (optional, manual invalidation only)

The standard model does not require long-lived AWS access keys. The AWS IAM role should trust this repository through GitHub OIDC and grant only the S3 permissions needed for the shared state bucket and the SE site bucket.

OIDC/IAM templates are under `infra/aws/`. They are copy/paste examples with placeholders and do not provision resources automatically.

## Recommended Checks

```bash
make test
DRY_RUN=1 make state-plan SITE=se
make preflight SITE=se
make production-check SITE=se
make current-export SITE=se
make api-export-seed SITE=se
make api-export-dirty-stage SITE=se
make pages SITE=se
make build SITE=se
make media-health-dry-run SITE=se LIMIT=100
```

`api-export-seed` is the first-run step for the site API cursor. Dirty CI uses `api-export-dirty-stage`, `deploy-api-changed`, and `api-export-commit` so the cursor moves only after changed API files are uploaded.

For scheduled content refreshes, run discovery/feed/archive on a worker with network access, then let CI validate the resulting files:

```bash
make archive-update SITE=se CHART_LIMIT=100 GENRE_LIMIT=100 PER_PODCAST=0
make current-export SITE=se
make api-export SITE=se
make pages SITE=se
make build SITE=se
```

For small chart drift, update only the touched genres and merge with existing chart data:

```bash
make archive-update-partial SITE=se GENRES="nyheter sport" GENRE_LIMIT=5
make pages-partial SITE=se GENRES="nyheter sport"
make partial-refresh SITE=se GENRES="nyheter sport" GENRE_LIMIT=5
```

`partial-refresh` reads the chart update manifest and skips page generation plus Hugo build when no chart payload changed.

For lightweight incremental feed refreshes:

```bash
make state-pull SITE=se
make preflight SITE=se
make api-refresh SITE=se
make state-push SITE=se
```

`feeds-ingest` consumes the global due queue and does not fullscan all podcasts in normal drift.

For quarterly media health:

```bash
make state-pull SITE=se
make preflight SITE=se
make media-health-quarterly SITE=se LIMIT=1000
make state-push SITE=se
```

This job writes only `data/state/media_health/global/**` and `data/archive/changes/media_health/**`. It does not deploy and does not delete canonical history or site/API files.

For static site builds:

```bash
make state-pull SITE=se
make preflight SITE=se
make static-refresh SITE=se
make state-push SITE=se
```

GitHub runners are ephemeral. `state-pull` restores `data/state`, `data/indexes`, global/site canonical data, and changes logs before jobs mutate state. It also writes `data/state/runs/state_sync/last_pull.json`. `state-push` persists feed-state, due rows, canonical episode updates, membership indexes, changes, API cursor, and final pending-manifest status after successful processing. Normal `state-push` does not delete remote objects.

The API refresh workflow runs preflight after state-pull and before ingest/export. Preflight checks site config, local state paths, cursor, pending manifest status, staged API files, deploy prefix, and the normal no-DB command surface without network calls.

The API refresh workflow deploys changed API files before committing the cursor. If deploy fails, commit and state-push do not run, so the next run can stage and deploy the same dirty runs again. If state-push fails after deploy and commit, the next run can redeploy the same changed files; that is idempotent and safer than missing uploads. Commit rewrites `api_export_pending.json` to `status="committed"` instead of deleting it, so add/overwrite-only state-push cannot leave a stale remote pending file active.

Pod pages are still static fallback pages. The browser hydrates episode lists from `/api/se/podcasts/<site_slug>/episodes.json` when that JSON exists; it does not fetch RSS.

`make build SITE=se` is the production build and always runs Hugo with `--minify`. Use `make build-dev SITE=se` for local unminified output.

Deploy remains a separate explicit step:

```bash
DRY_RUN=1 make deploy-api-changed SITE=se
DRY_RUN=1 make deploy-api-full SITE=se
DRY_RUN=1 make deploy-site-changed SITE=se
make deploy SITE=se
```

`deploy-api-changed` uploads only files from the pending manifest and never uses delete. `deploy-api-full` copies `site/static/api/se/**` to the site's `/api/se/` prefix without deleting remote objects. `deploy-site-changed` copies only the Hugo files affected by the scoped chart update manifest. Normal `make deploy SITE=se` copies the built site without remote delete. Use mirror targets only for controlled cleanup with explicit confirmation.

State sync requires `PODRIN_STATE_BUCKET` and uses `PODRIN_STATE_PREFIX` when present. The state bucket should be shared/global because future `fi`, `dk`, `no`, and `us` projections share global feed-state and canonical podcasts.

API JSON has short explicit cache headers from `data/sites/se.json`. CloudFront invalidation is separate from normal dirty refresh:

```bash
DRY_RUN=1 make invalidate-api SITE=se
```

Use invalidation for full seed/reset or urgent correction. Scheduled API refresh relies on short cache headers and does not invalidate every run.

For controlled cleanup, `state-push-mirror` can use remote delete only on the known state prefixes. It is not used by scheduled workflows and requires `CONFIRM_STATE_MIRROR=1` or a recent matching `last_pull` marker for real runs:

```bash
DRY_RUN=1 make state-push-mirror SITE=se
```

## Local state

The following generated files are operational state. Keep them out of source control and the public Pages artifact.

- `data/archive/changes/**`
- `data/archive/canonical/**`
- `data/indexes/sites/se/**`
- `data/indexes/global/**`
- `data/state/**`
- `data/state/runs/sites/se/api_export.json`
- `data/state/runs/sites/se/api_export_pending.json`
- `data/state/runs/state_sync/last_pull.json`
- `data/state/media_health/global/**`
- `data/archive/changes/media_health/**`
- `site/static/api/se/**`
- Hugo `site/public/**`
