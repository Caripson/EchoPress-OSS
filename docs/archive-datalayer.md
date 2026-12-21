# Archive Data Layer

The archive layer keeps old and new structures side by side while the pipeline moves to global podcast identity.

## Current Responsibilities

- Preserve legacy fallback data under `data/archive/canonical/se/**`.
- Store global podcast metadata under `data/archive/canonical/podcasts/<shard>/<podcast_uid>.json`.
- Store global episode snapshots under `data/archive/canonical/episodes/<shard>/<podcast_uid>/latest.json`.
- Store site-specific refs under `data/archive/canonical/sites/se/**`.
- Store indexes under `data/indexes/global/**` and `data/indexes/sites/se/**`.
- Store feed scheduling state globally under `data/state/feeds/global/<shard>/<podcast_uid>.json`.
- Store the global due queue under `data/state/due/global/<yyyy>/<mm>/<dd>/<hh>/<shard>.jsonl`.
- Store global media-health runtime state under `data/state/media_health/global/<shard>/<podcast_uid>.json`.
- Store per-site API export cursors under `data/state/runs/sites/<site_key>/api_export.json`.
- Persist runtime state for CI under object storage prefixes for `data/state`, `data/indexes`, `data/archive/canonical`, and `data/archive/changes`.

## Identity

`podcast_uid` is derived only from conservative feed URL normalization:

- trim surrounding whitespace
- lowercase scheme
- lowercase host
- remove URL fragment
- remove default ports for HTTP and HTTPS

Query strings, path case, redirects, Apple collection IDs, titles, and trailing slashes are not used for merging.

## Normal Flow

```bash
make state-pull SITE=se
make preflight SITE=se
make feeds-bootstrap-due-if-needed SITE=se LIMIT=10000
make feeds-ingest BATCH_LIMIT=500
make api-export-seed SITE=se
make api-export-dirty-stage SITE=se
make deploy-api-changed SITE=se
make api-export-commit SITE=se
make state-push SITE=se

make discover SITE=se
make archive-update SITE=se
make current-export SITE=se
make api-export SITE=se
make pages SITE=se
make build SITE=se
make media-health-dry-run SITE=se LIMIT=100
make media-health-smoke SITE=se LIMIT=5
make media-health-quarterly SITE=se LIMIT=1000
make production-check SITE=se
```

`site/data/**` is still written for Hugo compatibility. Direct chart and episode writes there are transitional; the target is that current export becomes the only writer.

## Due Queue

The due queue is append-only and global. It can contain stale rows.

`feed_state.next_check_at` is the source of truth:

- skip a due row when `row.due_at < feed_state.next_check_at`
- skip a due row when `feed_state.next_check_at > now`
- dedupe `podcast_uid` within one ingest run
- process at most `BATCH_LIMIT`

Before the first incremental ingest, run:

```bash
make feeds-bootstrap-due SITE=se LIMIT=10000
```

Bootstrap reads site membership/site refs for `se`, creates missing global feed-state for resolved feeds, and appends due rows for feeds that are due now. If site indexes are missing, it can seed them from current/legacy SE canonical data as a transitional fallback. It does not fetch RSS.

Scheduled CI should use:

```bash
make feeds-bootstrap-due-if-needed SITE=se LIMIT=10000
```

The if-needed mode checks existing global feed-state and the latest due row per `podcast_uid`. It avoids adding a duplicate row when an existing due row is still relevant for the current `feed_state.next_check_at`. Stale rows can remain in the append-only queue; `feed_state.next_check_at` remains the truth.

Queue observability and hygiene:

```bash
make feeds-due-stats
DRY_RUN=1 make feeds-due-compact
```

`feeds-due-stats` reports total rows, rows due now, unique podcast IDs, stale rows, file count, and bucket range. `feeds-due-compact` is conservative: it only removes stale old due rows where the row is older than the current feed-state next check. It never removes feed-state or canonical data.

Default compact rewrites due files in place. If all rows in a JSONL file are removed, the default result is an empty JSONL file rather than local file deletion. That makes compaction durable with the normal state-push, which does not delete remote objects. File deletion is only for an explicit cleanup mode and should be paired with a controlled mirror state push.

## Persistent State Sync

Ephemeral CI runners must pull file state before ingest/build and push it back after state-changing steps. The sync set is:

- `data/state/`
- `data/indexes/`
- `data/archive/canonical/`
- `data/archive/changes/`

`data/archive/raw/` is excluded by default because it can become large and is not required for incremental feed-state, site membership, API export, or dirty-run lookup.

Remote layout:

```text
s3://<state_bucket>/<state_prefix>/data/state/
s3://<state_bucket>/<state_prefix>/data/indexes/
s3://<state_bucket>/<state_prefix>/data/archive/canonical/
s3://<state_bucket>/<state_prefix>/data/archive/changes/
```

Use `PODRIN_STATE_BUCKET` for the bucket and `PODRIN_STATE_PREFIX` for the prefix. The prefix defaults to `echopress`.

Normal state-push is add/overwrite-only and does not use remote delete. `state-pull` writes `data/state/runs/state_sync/last_pull.json` with the site, bucket, prefix, pull time, and included paths. The explicit mirror push mode can delete only inside the known state prefixes:

```bash
DRY_RUN=1 make state-push-mirror SITE=se
CONFIRM_STATE_MIRROR=1 make state-push-mirror SITE=se
```

Mirror push is for controlled cleanup. It is not used by scheduled workflows while durable pending manifests and due compact rewrites cover normal cleanup needs.

## API Export

The site API is site-specific but reads global canonical episodes:

```text
site/static/api/se/podcasts/<site_slug>/episodes.json
```

Each JSON payload includes `version`, `site_key`, `site_slug`, `podcast_uid`, `updated_at`, and an `episodes` array. Episode rows expose only browser-facing fields such as `id`, `guid`, `title`, `description`, `published_at`, `duration`, `audio_url`, `page_url`, and `image`.

Dirty export:

```bash
make api-export-seed SITE=se
make deploy-api-full SITE=se

make api-export-dirty-stage SITE=se
make deploy-api-changed SITE=se
make api-export-commit SITE=se
```

Seed export is the explicit first-run step. It exports all exportable `se` podcast episode JSON and writes the per-site cursor. Pair seed with a full API deploy so remote API files match the cursor.

Dirty export is staged. `api-export-dirty-stage` reads all unexported global change runs, deduplicates `podcast_uid`, maps each dirty global podcast to the `se` `site_slug`, skips dirty podcasts that are not members of `se`, writes changed local API files, and writes this pending manifest:

```text
data/state/runs/sites/se/api_export_pending.json
```

The manifest contains `changes_run_ids`, `podcast_uids`, and the exact `files` to upload under `api/se/...`. Stage does not move the cursor.

The pending manifest has a durable status. Stage writes `status="pending"`. Commit rewrites the same `api_export_pending.json` to `status="committed"` and adds `committed_at`; abort rewrites it to `status="aborted"` and adds `aborted_at`. Commit and abort also archive a copy under `data/state/runs/sites/se/api_exports/`, but they do not need to remove the pending file.

The cursor is written atomically after a successful export:

```text
data/state/runs/sites/se/api_export.json
```

`deploy-api-changed` uploads only files listed in an active pending manifest and never uses delete. It will not deploy a manifest whose status is already `committed` or `aborted`. `api-export-commit` moves the cursor only after changed deploy succeeds. If changed deploy fails before commit, the cursor remains unchanged and the next run stages the same dirty runs again.

No-op dirty runs are represented by a manifest with `files=[]`. Changed deploy treats that as success, and commit advances the cursor across those runs so they are not processed forever.

If no cursor exists yet, dirty export reports that seed is required and does not silently perform a full export. The older explicit latest mode remains available for local checks:

```bash
python3 -m echopress.cli api export --site se --dirty-from latest
```

API cache configuration lives in `data/sites/se.json`:

- `api_cache_control`: short cache header for JSON, default `public,max-age=60`
- `api_s3_prefix`: `api/se/`
- `cloudfront_distribution_env`: env var for manual invalidation
- `api_invalidation_paths`: `["/api/se/*"]`

CloudFront invalidation is not part of normal dirty refresh. Use `make invalidate-api SITE=se` for a full reset/seed or urgent correction.

## Pod Page Hydration

Hugo continues to render static pod pages from `site/data/**`. Each pod page includes a hydration hook with `site_key`, `site_slug`, `podcast_uid`, and `/api/se/podcasts/<site_slug>/episodes.json`.

The browser reads only Podrin's exported JSON. It never reads RSS directly. If the API response is missing, invalid, or unavailable, the static Hugo episode list remains unchanged.

## Media Health

Media health is a runtime cleanup signal, not canonical content. It is global by `podcast_uid`:

```text
data/state/media_health/global/<shard>/<podcast_uid>.json
```

Quarterly checks read SE site membership, map each site podcast to the global `podcast_uid`, and inspect recent global canonical episodes. The job checks episode audio first, then feed/podcast URL. Audio checks start with HTTP `HEAD`; hosts that reject or mishandle HEAD fall back to `GET` with `Range: bytes=0-0`. Full mp3 files are not downloaded.

The policy is intentionally conservative:

- one failure never hides or removes a podcast
- episode `gone_candidate` requires 3 consecutive failures by default
- podcast `retired_candidate` requires 3 consecutive podcast/feed failures and at least 80% failed checked episodes
- canonical history is never deleted
- patch 8 only writes health-state and `data/archive/changes/media_health/<run_id>.json`

The media-health change log marks `dirty.podcasts` when health status changes. It does not mark `episode_json` dirty in patch 8 because the public API does not yet use health-state.
