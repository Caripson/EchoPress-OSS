# EchoPress

[![CI](https://github.com/Caripson/EchoPress-OSS/actions/workflows/ci.yml/badge.svg)](https://github.com/Caripson/EchoPress-OSS/actions/workflows/ci.yml)
[![Publish EchoPress](https://github.com/Caripson/EchoPress-OSS/actions/workflows/pages.yml/badge.svg)](https://github.com/Caripson/EchoPress-OSS/actions/workflows/pages.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-20201c)](LICENSE)

**Built by [Johan Caripson](https://github.com/Caripson).** EchoPress turns podcast charts and RSS feeds into searchable websites. Python keeps a local database of shows, episodes and chart history. Hugo publishes five language editions in one build. Podrin is the included example theme. You can replace its home page and styles while keeping the search and audio player.

**[Project website](https://caripson.github.io/EchoPress-OSS/) · [På svenska](https://caripson.github.io/EchoPress-OSS/sv/) · [Live Podrin demo](https://caripson.github.io/EchoPress-OSS/demo/) · [Svensk guide](docs/guide-sv.md)**

[![EchoPress project page with a microphone and printed audio waveform](pages/static/images/social.jpg)](https://caripson.github.io/EchoPress-OSS/)

## Quick start

Use Python 3.11 or newer, [Hugo Extended 0.148.2](https://github.com/gohugoio/hugo/releases/tag/v0.148.2), Git and Make. The following commands work in a POSIX shell. Internet access is required for the live chart. No API keys or cloud account are needed.

```sh
git clone https://github.com/Caripson/EchoPress-OSS.git
cd EchoPress-OSS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-demo.txt
make demo-preview
```

Open [the project](http://127.0.0.1:1314/) or [the directory](http://127.0.0.1:1314/demo/). Press Ctrl+C to stop the server. Use `make demo-preview DEMO_PORT=9000` to change the port.

## Try a different theme or language

After installing the demo dependencies, choose a command. The five-site examples work offline with a generated audio sample. Stop the previous server with Ctrl+C first.

| Command | What opens |
| --- | --- |
| `make multisite-preview` | The Podrin design in [Swedish](http://127.0.0.1:1320/), [English](http://127.0.0.1:1321/), [Danish](http://127.0.0.1:1322/), [Norwegian](http://127.0.0.1:1323/) and [Finnish](http://127.0.0.1:1324/). |
| `make multisite-preview THEME=paper` | A different home page, layout and typography, using the same shows, search and player. |
| `make multisite-example` | Five static sites and a working local database in `build/multisite-example/`, without a server. |

**Make your own theme** by copying [Paper](site/themes/paper/) to an unused directory such as `site/themes/studio/`. Edit `assets/theme.css` for colors and typography. Add or edit `layouts/partials/theme/home.html` to change the layout. Start with `make multisite-preview THEME=studio`. The [theme guide](docs/themes.md) includes a complete example.

**Publish in several languages** with `make content-all COUNTRIES="se us dk no fi" CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3` followed by `make build`. This fetches real feeds. Each market gets its own search index, chart, API files, domain and HTML language code. See [five sites from one catalog](docs/multisite.md) for directories, language suffixes and host settings.

## Inside the local database

Search for Radio Atlas in the offline example. Its one RSS address appears on five sites. Each country keeps its own ranking while all five share a podcast ID and episode history. The data is local and readable in a text editor.

- `data/archive/` stores the current snapshots, episode history and changes between runs.
- `data/indexes/` maps feed IDs to podcasts and podcast IDs to sites.
- `data/state/` keeps the fetch schedule, HTTP validators, due queue and per-site export progress.

These directories live inside `build/multisite-example/` in the sample and at the project root for real builds. A static host serves the finished pages. The [older SQLite module](echopress/db.py) is available separately for Python scripts.

[Inspect one show and try SQLite](docs/local-archive.md) · [Refresh just one category](docs/local-archive.md#update-a-single-chart-category) · [Schedule feeds](docs/local-archive.md#let-the-queue-decide-what-to-fetch) · [Publish new episodes between builds](docs/local-archive.md#publish-fresh-episodes-between-html-builds)

## What the demo does

- Reads a single Swedish chart with up to 20 shows. Each show gets up to three playable episodes from its RSS feed.
- Uses the Podrin theme for the [directory](https://caripson.github.io/EchoPress-OSS/demo/), [chart](https://caripson.github.io/EchoPress-OSS/demo/charts/) and [categories](https://caripson.github.io/EchoPress-OSS/demo/genres/). Visitors can search for a show or publisher.
- Plays episodes in Podrin’s responsive player. Open the full player to see the artwork, skip 15 seconds or change speed. Audio streams directly from the publisher. Browser audio controls are available when JavaScript is off.
- Produces English and Swedish project pages, canonical URLs, language links, social previews, JSON-LD and an XML sitemap.
- Rebuilds on Mondays at 05:17 UTC through [GitHub Actions](.github/workflows/pages.yml). A failed build leaves the last successful deployment online.

[See Podrin on iMac, iPad and iPhone](https://caripson.github.io/EchoPress-OSS/#themes). Select any device to enlarge its screenshot.

Run `make demo` to produce the static site in `build/pages/`. For a subdirectory, set `PAGES_BASE_URL` to its full public URL. See [Publish on GitHub Pages](docs/pages.md) for deployment, feed restrictions and troubleshooting.

## Build a larger directory

The full pipeline has separate limits for each chart and genre. Start with one country, then reuse the same local archive for additional markets. Use a fresh checkout for experiments with live data.

```sh
python -m pip install -r requirements.txt
make content SITE=se CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make hugo-server SITE=se HUGO_FAST=0
```

See the [pipeline guide](docs/pipeline.md), [archive layout](docs/archive-datalayer.md) and [optional AWS workflows](docs/ci-workflows.md). Review branding, domains, feed sources, contact details and policy pages before publishing your own site. Deployment buckets and analytics identifiers start empty.

## Development

| Command | Purpose |
| --- | --- |
| `make test` | Run the tests without fetching live feeds. Install Hugo for integration coverage. |
| `make lint` | Check Python with Ruff and Black. |
| `make format` | Apply formatting and safe lint fixes. |
| `make ci` | Run Python checks and the test suite. |
| `make test-player` | Exercise the player and interactive project guide in Chromium with local fixtures. See [browser setup](CONTRIBUTING.md#test-the-player). |
| `make build` | Render the multisite example under `site/public/`. |

The generator lives in [echopress/](echopress/). The [Pages project](pages/) shares the header, artwork mosaics, player, styles and scripts with [Podrin](site/). Its build copies selected theme files so local archives stay out of the demo. See also [site settings](data/sites/) and [tests](tests/).

## Contribute

Start with the [contribution guide](CONTRIBUTING.md). [Report a bug or suggest a feature](https://github.com/Caripson/EchoPress-OSS/issues/new/choose). For security issues, follow the [private reporting instructions](SECURITY.md).

## License

EchoPress is available under the [MIT license](LICENSE). See [credits and scope](NOTICE.md) for third-party fonts, software and podcast content.
