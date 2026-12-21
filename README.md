# EchoPress

[![CI](https://github.com/Caripson/EchoPress-OSS/actions/workflows/ci.yml/badge.svg)](https://github.com/Caripson/EchoPress-OSS/actions/workflows/ci.yml)
[![Publish EchoPress](https://github.com/Caripson/EchoPress-OSS/actions/workflows/pages.yml/badge.svg)](https://github.com/Caripson/EchoPress-OSS/actions/workflows/pages.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-20201c)](LICENSE)

Build a static podcast directory from Apple Podcasts charts and public RSS feeds. Python discovers shows and reads their feeds. Hugo turns the results into searchable listings, individual show pages and a sitemap.

**[Project website](https://caripson.github.io/EchoPress-OSS/) · [På svenska](https://caripson.github.io/EchoPress-OSS/sv/) · [Live Podrin demo](https://caripson.github.io/EchoPress-OSS/demo/)**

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

## What the demo does

- Reads a single Swedish chart with up to 20 shows. Each show gets up to three playable episodes from its RSS feed.
- Uses the Podrin theme for the [directory](https://caripson.github.io/EchoPress-OSS/demo/), [chart](https://caripson.github.io/EchoPress-OSS/demo/charts/) and [categories](https://caripson.github.io/EchoPress-OSS/demo/genres/). Visitors can search for a show or publisher.
- Plays episodes in Podrin’s responsive player. Open the full player to see the artwork, skip 15 seconds or change speed. Audio streams directly from the publisher. Browser audio controls are available when JavaScript is off.
- Produces English and Swedish project pages, canonical URLs, language links, social previews, JSON-LD and an XML sitemap.
- Rebuilds on Mondays at 05:17 UTC through [GitHub Actions](.github/workflows/pages.yml). A failed build leaves the last successful deployment online.

Run `make demo` to produce the static site in `build/pages/`. For a subdirectory, set `PAGES_BASE_URL` to its full public URL. See [Publish on GitHub Pages](docs/pages.md) for deployment, feed restrictions and troubleshooting.

## Build a larger directory

The full pipeline supports Sweden, the United States, Denmark, Norway and Finland. It keeps a file-based archive, schedules feed updates, builds genre pages and exports per-show episode JSON. Podrin is the included example theme. The larger pipeline has separate limits for every chart and genre.

```sh
python -m pip install -r requirements.txt
make content SITE=se CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make hugo-server SITE=se
```

See the [pipeline guide](docs/pipeline.md), [archive layout](docs/archive-datalayer.md) and [optional AWS workflows](docs/ci-workflows.md). Review branding, domains, feed sources, contact details and policy pages before publishing your own site. Deployment buckets and analytics identifiers start empty.

## Development

| Command | Purpose |
| --- | --- |
| `make test` | Run the tests without fetching live feeds. Install Hugo for integration coverage. |
| `make lint` | Check Python with Ruff and Black. |
| `make format` | Apply formatting and safe lint fixes. |
| `make ci` | Run Python checks and the test suite. |
| `make test-player` | Exercise the player in Chromium with local audio. See [browser setup](CONTRIBUTING.md#test-the-player). |
| `make build` | Render the multisite example under `site/public/`. |

The generator lives in [echopress/](echopress/). The [Pages project](pages/) shares the header, artwork mosaics, player, styles and scripts with [Podrin](site/). Its build copies selected theme files so local archives stay out of the demo. See also [site settings](data/sites/) and [tests](tests/).

## Contribute

Start with the [contribution guide](CONTRIBUTING.md). [Report a bug or suggest a feature](https://github.com/Caripson/EchoPress-OSS/issues/new/choose). For security issues, follow the [private reporting instructions](SECURITY.md).

## License

EchoPress is available under the [MIT license](LICENSE). See [credits and scope](NOTICE.md) for third-party fonts, software and podcast content.
