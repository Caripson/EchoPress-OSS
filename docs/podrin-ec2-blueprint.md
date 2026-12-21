# Podrin EC2 Blueprint

This blueprint describes the file-based normal drift path.

## Directory Layout

```text
/opt/podrin/repo
/opt/podrin/log
/opt/podrin/backup
```

The working directory contains generated archive and index files. Keep them out of Git.

- `data/archive/**`
- `data/indexes/**`
- `data/state/feeds/global/**`
- `data/state/due/global/**`
- `data/state/runs/sites/se/api_export.json`
- `site/static/api/**`

## Environment

Set deploy-specific values outside the repository:

```bash
export AWS_DEFAULT_REGION=eu-north-1
export PODRIN_STATE_BUCKET="your-private-state-bucket"
export S3_BUCKET_SE="your-site-bucket"
export PODRIN_STATE_PREFIX=echopress
export CLOUDFRONT_DISTRIBUTION_ID_SE=
```

Set `S3_BUCKET_SE` before deploying. The example configuration has no default bucket.

## Scheduled Jobs

Discovery plus ingest:

```bash
cd /opt/podrin/repo
make archive-update SITE=se CHART_LIMIT=100 GENRE_LIMIT=100 PER_PODCAST=0 >> /opt/podrin/log/archive-se.log 2>&1
```

Build and deploy:

```bash
cd /opt/podrin/repo
make state-pull SITE=se
make preflight SITE=se
make production-check SITE=se
make current-export SITE=se
make api-export-seed SITE=se
make pages SITE=se
make build SITE=se
make deploy SITE=se
make state-push SITE=se
```

Lightweight feed/API refresh:

```bash
cd /opt/podrin/repo
make state-pull SITE=se
make preflight SITE=se
make feeds-bootstrap-due-if-needed SITE=se LIMIT=10000
make feeds-ingest BATCH_LIMIT=500
make api-export-dirty-stage SITE=se
make deploy-api-changed SITE=se
make api-export-commit SITE=se
make state-push SITE=se
```

Quarterly media-health check:

```bash
cd /opt/podrin/repo
make state-pull SITE=se
make preflight SITE=se
make media-health-quarterly SITE=se LIMIT=1000
make state-push SITE=se
```

After bootstrap, scheduled due rows keep the queue populated. The queue is global, so later `fi`, `dk`, `no`, and `us` site projections can share RSS ingest instead of fetching the same global feed per site.

Run `api-export-seed` once before scheduled dirty exports, then run `make deploy-api-full SITE=se` or a full site deploy. Dirty refresh is two-phase: stage writes changed API files and a pending manifest, changed deploy uploads only those files, and commit advances the per-site cursor after deploy succeeds.

The pending manifest is durable: commit and abort change `data/state/runs/sites/se/api_export_pending.json` to a final status instead of deleting it. This keeps normal state-push compatible with object storage sync that does not delete remote files.

Pod pages render a static Hugo fallback and then hydrate from `/api/se/podcasts/<site_slug>/episodes.json`. `deploy-api-changed` can upload changed API files more frequently than full Hugo output; keep bucket/domain lookup centralized in `data/sites/se.json`.

Persistent state sync stores `data/state`, `data/indexes`, `data/archive/canonical`, and `data/archive/changes` under the configured state prefix. Raw archive input is not included by default. Use a shared state bucket for all site projections because RSS ingest and canonical podcasts are global.

`state-pull` records `data/state/runs/state_sync/last_pull.json`. Normal state-push is add/overwrite-only. `state-push-mirror` is explicit cleanup tooling and can delete only within known state prefixes after confirmation or a recent matching pull.

GitHub Actions should use AWS OIDC through GitHub Variables: `S3_BUCKET_SE`, `PODRIN_AWS_ROLE_ARN`, `PODRIN_AWS_REGION`, `PODRIN_STATE_BUCKET`, optional `PODRIN_STATE_PREFIX`, and optional `PODRIN_CLOUDFRONT_DISTRIBUTION_ID_SE`. Do not configure long-lived AWS keys in the repository. IAM/OIDC example templates are under `infra/aws/`.

`make build SITE=se` is the production Hugo build and always uses `--minify`. `make build-dev SITE=se` is only for local unminified output.

Media-health cleanup is conservative. It writes global state under `data/state/media_health/global/**` and changes under `data/archive/changes/media_health/**`, checks episode audio before feed health, uses HEAD with Range GET fallback, and never deletes canonical history or site/API files.

API JSON uses short cache headers from `data/sites/se.json`. CloudFront invalidation is separate from dirty API refresh:

```bash
DRY_RUN=1 make invalidate-api SITE=se
```

Use invalidation only for full seed/reset or urgent correction.

Dry-run the copy plans with:

```bash
DRY_RUN=1 make deploy-api-changed SITE=se
DRY_RUN=1 make deploy-api-full SITE=se
DRY_RUN=1 make deploy-site-changed SITE=se
DRY_RUN=1 make state-pull SITE=se
DRY_RUN=1 make state-push SITE=se
DRY_RUN=1 make state-push-mirror SITE=se
make preflight SITE=se
```

## Backup

Back up the file layer:

```bash
rsync -a data/archive/ /opt/podrin/backup/archive/
rsync -a data/indexes/ /opt/podrin/backup/indexes/
rsync -a data/state/ /opt/podrin/backup/state/
```
