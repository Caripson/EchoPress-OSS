# Multisite pipeline

EchoPress includes a larger, file-based podcast directory in the Podrin theme. For the bounded GitHub Pages example, see [the demo guide](pages.md).

For a first look, `make multisite-preview` runs five local sites with synthetic feeds. Switch designs with `make multisite-preview THEME=paper`. See the [five-site walkthrough](multisite.md), [theme guide](themes.md), [local database and SQLite examples](local-archive.md) or [svensk guide](guide-sv.md).

## Build a directory locally

Run from the root of a clean checkout after [setting up the development environment](../CONTRIBUTING.md). Use a separate working directory for experiments with existing archives. Live charts and feeds can be large.

```sh
make content SITE=se CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make build SITE=se
make hugo-server SITE=se HUGO_FAST=0
```

`SITE` can be `se`, `us`, `dk`, `no` or `fi`. `COUNTRY` remains an alias. `CHART_LIMIT` applies to the overall chart, `GENRE_LIMIT` applies separately to each genre and feed overrides can add sources. These settings are independent of the hard cap in the Pages demo.

For a smaller single-genre experiment, run:

```sh
make archive-update-partial SITE=se GENRES=nyheter GENRE_LIMIT=2 PER_PODCAST=3
make current-export SITE=se
make pages SITE=se PER_PODCAST=3
make build SITE=se
```

A quick preview of Sweden and the US is also available with `./test.sh --multisite --quick`. The script binds to loopback and rebuilds generated content. It serves the US on port 8000, Sweden on 8001 and the country chooser on 8002. Set `PORT_EN`, `PORT_SV` and `PORT_LANDING` to change the ports.

## How data flows

| Step | Command | Result |
| --- | --- | --- |
| Discover | `make discover SITE=se` | Read overall and genre charts from Apple. |
| Ingest | `make archive-update SITE=se` | Refresh charts, fetch RSS and record archive changes. |
| Project | `make current-export SITE=se` | Populate the working Hugo data files from the archive. |
| Export | `make api-export SITE=se` | Write per-show JSON under `site/static/api/se/`. |
| Generate | `make pages SITE=se PER_PODCAST=3` | Generate show, episode and genre Markdown. |
| Render | `make build` | Build minified HTML under `site/public/`. |

Show pages include a static episode list. When JavaScript is available, the browser checks `/api/se/podcasts/<site_slug>/episodes.json` for newer data. An invalid or absent response leaves the original list visible. Set `PER_PODCAST=0` to skip individual episode Markdown pages.

Generated content has a country suffix such as `_index.se.md` or `<slug>.us.md`. The projection directories are ignored by Git. Before hosting, customize the domains and copy in `site/hugo.toml`, `site/content/pages/`, `site-landing/` and `data/sites/`. Analytics are off by default. Review your consent and privacy setup before enabling analytics.

## Incremental refreshes

Use the [archive guide](archive-datalayer.md) for identity, feed scheduling, state persistence and episode JSON. After a successful seed, the usual local sequence is:

```sh
make feeds-bootstrap-due-if-needed SITE=se LIMIT=10000
make feeds-due-stats
make feeds-ingest SITE=se BATCH_LIMIT=50
make api-export-dirty-stage SITE=se
```

The staged API manifest and the committed export cursor are separate. Upload successfully before running `make api-export-commit SITE=se`. Use `make api-export-abort SITE=se` to abandon the pending manifest. The [frequency guide](frequent-podcasts.md) explains the compatibility export.

To update only selected chart categories, use `GENRES="nyheter sport"` or `SUBGENRES="nyheter/politik"` with `archive-update-partial`. Follow with `current-export-from-chart-update` and `pages-from-chart-update`. A partial run preserves unrelated charts.

## Optional deployment and maintenance

- [AWS workflows](ci-workflows.md) and [example IAM policies](../infra/aws/) cover OIDC, site deployment and shared state. Set `S3_BUCKET_SE` explicitly. There is no preconfigured bucket.
- Use `make production-check SITE=se` to check configuration without deploying. Set `STRICT=1` to require AWS settings. Try `DRY_RUN=1 make deploy SITE=se` before a real upload.
- The targets `static-refresh`, `static-refresh-partial` and `api-refresh` include deployment. The separate mirror targets can delete remote files. Review their plans before use.
- Run `make media-health-dry-run SITE=se LIMIT=5` for a plan. The smoke and quarterly targets use the network. The quarterly target writes health state.
- The [EC2 example](podrin-ec2-blueprint.md) and [local scale script](../scripts/local/se-scale-soak.sh) are for larger installations. Read the script before starting a large network run.
- [Transcription and review](transcription-review.md) are optional and have separate dependencies.
