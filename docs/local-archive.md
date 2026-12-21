# Open the local podcast database

The full EchoPress pipeline keeps its database on disk as JSON files and append-only JSON Lines logs. Python reads and updates the files. Hugo builds a snapshot for each country. The published sites need only static hosting.

The [GitHub Pages demo](pages.md) is deliberately small. Each run reads the current Swedish chart and public feeds in a fresh workspace. To see the persistent archive, try the [offline example](multisite.md) below.

## Follow one show from RSS to HTML

From the repository root, follow the [quick start](../README.md#quick-start) through the dependency installation, then run this instead of starting the live demo.

```sh
make multisite-example
```

Under `build/multisite-example/` you now have five sites, a shared show called Radio Atlas and one local show for each market. That makes six unique feeds for ten chart entries. The sample uses the same RSS parser, archive, scheduler bootstrap, API exporter, Markdown generators and Hugo templates as the full pipeline. It skips discovery and network requests. Rebuilding replaces this example directory. Keep your own data elsewhere.

Run this from the repository root to inspect the shared show.

```sh
python - <<'PY'
import json
from pathlib import Path

root = Path("build/multisite-example")
def read(path):
    return json.loads((root / path).read_text(encoding="utf-8"))

rows = read("data/indexes/sites/se/podcast_membership.json")["podcasts"]
show = next(row for row in rows if row["title"] == "Radio Atlas")
uid = show["podcast_uid"]
print("Shared ID", uid)
print("Published in", sorted(read("data/indexes/global/podcast_sites.json")[uid]))
latest = read(f"data/archive/canonical/episodes/{uid[:2]}/{uid}/latest.json")
print("Latest episode", latest["episodes"][0]["title"])
print("Swedish API", f"site/static/api/se/podcasts/{show['site_slug']}/episodes.json")
PY
```

You should see `['dk', 'fi', 'no', 'se', 'us']` and `Radio Atlas · 01`. Open `build/multisite-example/site/public/se/pod/101/radio-atlas/index.html` through [the preview server](multisite.md#preview-the-five-sites) to use the player. The browser only needs the public site.

## What makes two feeds the same?

EchoPress derives a `podcast_uid` from the [normalized feed address](../echopress/identity.py). For example, `https://EXAMPLE.org:443/show.xml#recent` and `https://example.org/show.xml` resolve to the same ID. The path’s letter case, a trailing slash and query parameters can change the server’s response, so EchoPress preserves them. Similar titles alone never merge two shows.

One global record can appear on many sites. Each site keeps its own membership, public slug and ranking information. Episode identity uses a GUID with the episode link as a fallback. The index tracks the content hash so edits are detectable. The JSONL file records newly seen episodes. Check the latest snapshot for revised text.

## What to open and back up

For real builds the paths below are relative to the repository root. For the offline sample prepend `build/multisite-example/`. The shard is the first two characters of the shared ID.

| If you want to see… | Open this path |
| --- | --- |
| The global podcast record | `data/archive/canonical/podcasts/<shard>/<uid>.json` |
| Current episodes, known GUIDs and the first copy of each episode | `data/archive/canonical/episodes/<shard>/<uid>/` with `latest.json`, `episode_index.json` and `episodes.jsonl` |
| A market’s references and chart positions | `data/archive/canonical/sites/<site>/podcast_refs/` |
| The mapping from a show to all its sites | `data/indexes/global/podcast_sites.json` |
| One market’s shows and public slugs | `data/indexes/sites/<site>/podcast_membership.json` |
| Chart and show snapshots used by `current-export` | `data/archive/canonical/<site>/charts.json` and `podcasts/<id>.json` |
| Differences between runs and original snapshots | `data/archive/changes/` and `data/archive/raw/<site>/<run>/` |
| The next polling time, HTTP validators and cached RSS when available | `data/state/feeds/global/<shard>/` |
| Scheduled checks by UTC hour | `data/state/due/global/<year>/<month>/<day>/<hour>/` |
| The last successful per-site API export | `data/state/runs/sites/<site>/api_export.json` |

**Keep a private backup of `data/archive/`, `data/indexes/` and `data/state/` together.** Pause writers while copying, keep local settings and custom themes separately, and test a restore in a fresh checkout. The default raw retention is ten runs per country. Generated Hugo files in `site/data/` and `site/content/` are working copies. Keep local snapshots, feed URLs with private tokens, API credentials and databases out of Git and out of the web root.

To restore a Swedish site from a saved catalog, place the three directories back under `data/` in a clean checkout. Use `make current-export SITE=se`, `make api-export SITE=se`, `make pages SITE=se PER_PODCAST=3` and `make build`. This reads the local snapshots without fetching new charts. Inspect `site/public/se/` before publishing. See the [archive reference](archive-datalayer.md) for shared state and export recovery.

## Recipes

The following commands target a real local checkout after the [first content run](pipeline.md#build-a-directory-locally). Commands that refresh feeds and charts contact publishers. No command in this guide uploads a site.

### Let the queue decide what to fetch

```sh
make feeds-bootstrap-due-if-needed SITE=se
make feeds-due-stats
make feeds-ingest SITE=se BATCH_LIMIT=25 PER_PODCAST=3
make feeds-due-compact DRY_RUN=1
```

The bootstrap starts from a site's membership. The **due queue is global**. An ingest batch can include feeds used by several countries. Old queue rows can remain after a reschedule. The worker checks `next_check_at` and deduplicates IDs within a batch. When a publisher sends ETag or Last-Modified, a conditional request can get an HTTP 304 and reuse cached data.

The [incremental scheduler](../echopress/scheduler.py) uses these intervals after a successful check.

| Feed status or age of newest episode | Next check |
| --- | --- |
| New or marked hot | 1 hour |
| Up to 24 hours | 2 hours |
| Over 24 hours to 7 days | 12 hours |
| Over 7 to 30 days | 1 day |
| Over 30 to 180 days, or unknown | 7 days |
| Older than 180 days | 30 days |

Consecutive failures wait 1 hour, 3 hours, 12 hours, 24 hours, then 7 days. A failed chart refresh can retain the previous chart. During promotion a previously populated country snapshot also survives an empty episode list.

### Update a single chart category

```sh
make archive-update-partial SITE=se GENRES=nyheter GENRE_LIMIT=5 PER_PODCAST=3
make current-export-from-chart-update SITE=se
make pages-from-chart-update SITE=se
make build
```

The first command merges the selected chart into the existing data. The next two use that run’s changes to refresh affected inputs, genre pages and show pages. For a subcategory use `SUBGENRES=nyheter/politik`. The final Hugo render still builds the site. Generate episode Markdown separately with `make episodes SITE=se PER_PODCAST=3` if needed.

### Publish fresh episodes between HTML builds

Use `make api-export-seed SITE=se` once to export the initial lists and establish a cursor. Publish those files with your static site. After an incremental feed run, stage just the changed lists.

```sh
make api-export-dirty-stage SITE=se
python -m json.tool data/state/runs/sites/se/api_export_pending.json
```

Upload the files in the manifest to your own host. **Only after a successful upload**, run `make api-export-commit SITE=se`. To abandon a pending export use `make api-export-abort SITE=se`. Staging alone leaves the successful cursor in place.

On a show page, [the browser script](../site/static/js/podcast-episodes.js) reads `/api/<site>/podcasts/<site_slug>/episodes.json` and updates the list. An unavailable or malformed response leaves the original HTML visible. New shows, changed navigation and new static episode pages still need a site build.

### Correct a feed and check media

- [Feed overrides](../site/config/feed_overrides.se.yml) match an Apple ID to a replacement `feedUrl`. Put a country’s entries in `site/config/feed_overrides.<site>.yml`.
- [Exclusions](../site/config/exclusions.se.yml) skip selected listings. The [frequent list](frequent-podcasts.md) also supports the older hot-feed export.
- `make media-health-dry-run SITE=se LIMIT=5` previews the work without contacting publishers. A live media check tries HTTP HEAD and can request just the first byte if needed. Read the [media health guide](archive-datalayer.md#media-health) before applying changes.

## SQLite for Python scripts

EchoPress also includes an older [SQLite module](../echopress/db.py) with tables for shows, episodes, fetch history and jobs. Python callers explicitly choose a file and initialize it. The CLI, local file archive and GitHub Pages build work independently of SQLite. The stores do not synchronize automatically.

Try this in a separate Python process. The temporary file is removed on exit.

```sh
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from echopress import db

with TemporaryDirectory() as folder:
    db.enable_db(Path(folder) / "sample.sqlite")
    db.init_db()
    db.upsert_podcast(
        id="101", name="Radio Atlas", artist="EchoPress",
        feed_url="https://example.org/101.xml", slug="radio-atlas",
        country="se", artwork_url=None,
    )
    with db.connect() as connection:
        print(connection.execute("SELECT id, name, country FROM podcasts").fetchall())
PY
```

Expected result is `[('101', 'Radio Atlas', 'se')]`. For a persistent project, keep the SQLite file private and use SQLite’s backup facilities. The connection helper enables write-ahead logging and foreign keys.
