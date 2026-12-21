# Five podcast sites from one catalog

EchoPress can build five independent sites in one Hugo run. Each site has its own language, country chart, categories, search results, episode API and domain. A shared podcast uses the same global feed record. Its audio and editorial copy stay in the publisher’s language.

The English and Swedish [project website](https://caripson.github.io/EchoPress-OSS/) describes the software. The [live Podrin demo](https://caripson.github.io/EchoPress-OSS/demo/) follows one Swedish chart. The commands below run the full multisite design locally.

## Preview the five sites

Follow the [quick start](../README.md#quick-start) through the dependency installation. In the repository root run one command.

```sh
make multisite-preview
```

Open the Swedish site and use the country switcher. Search for **Radio Atlas** in any language, play a short chime and check the other show on each chart. The second show is unique to that country. The example uses synthetic feeds, local covers and generated audio. It can run offline after setup.

| Site | Preview | Hugo key | HTML language | Show file | Output below `site/public/` |
| --- | --- | --- | --- | --- | --- |
| Sverige | [Svenska](http://127.0.0.1:1320/) | `se` | `sv-SE` | `_index.se.md` | `se/` |
| United States | [English](http://127.0.0.1:1321/) | `us` | `en-US` | `_index.us.md` | `us/` |
| Danmark | [Dansk](http://127.0.0.1:1322/) | `dk` | `da-DK` | `_index.dk.md` | `dk/` |
| Norge | [Norsk](http://127.0.0.1:1323/) | `no` | `nb-NO` | `_index.no.md` | `no/` |
| Suomi | [Suomi](http://127.0.0.1:1324/) | `fi` | `fi-FI` | `_index.fi.md` | `fi/` |

Stop with Ctrl+C. To use different ports set `MULTISITE_PORT=1420` and check Hugo’s output for the actual addresses. To compare themes, run `make multisite-preview THEME=paper`. For a build without a server use `make multisite-example`.

The [example builder](../scripts/multisite_example.py) works inside `build/multisite-example/`. The sample’s archive lives under `data/` there and the five sites under `site/public/`. The next run replaces the example. Edit your theme under `site/themes/` in the checkout.

## What changes between languages?

1. [Market settings](../data/sites/) map site keys to Apple storefronts, languages, locales and optional publishing targets. `se` selects Sweden and `us` selects the United States.
2. [Locale definitions](../echopress/locale.py) supply headings, localized category names, slugs and Markdown suffixes. The category *News* becomes *Nyheter*, *Nyheder* or *Uutiset* depending on the market.
3. [Hugo configuration](../site/hugo.toml) sets `languageName`, `languageCode`, `baseURL`, categories and each site's API mount. Use distinct base URLs for the different hosts. Update the example domains here and in the matching market files.
4. [Translation files](../site/i18n/) provide interface labels, including search, playback and accessibility text. Edit the entries under the same key in all five files. Translate any additional editorial, contact and policy pages you publish. The included long-form information pages cover Swedish and US English.
5. The generators emit one file per language. The same show can have `site/content/pod/101/radio-atlas/_index.se.md` and `_index.us.md`. Individual episode files end in `.se.md`, `.us.md` and so on. The key must match the name of the Hugo language table. An English page uses `.us.md` in this setup.

The public path for Radio Atlas is `/pod/101/radio-atlas/` on each host. Each page links to its translations using `hreflang`. Search results live in the host’s `/search-index.json`. The Swedish page can refresh from `/api/se/podcasts/radio-atlas-101/episodes.json` and the US page from `/api/us/podcasts/radio-atlas-101/episodes.json`.

## Build with real charts

Use a clean checkout and install the [development dependencies](../CONTRIBUTING.md). Internet access is required. Try one country first.

```sh
make content SITE=se CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make build
```

To fetch several markets in sequence and render them together, list their keys.

```sh
make content-all COUNTRIES="se us dk no fi" CHART_LIMIT=10 GENRE_LIMIT=2 PER_PODCAST=3
make build
```

`CHART_LIMIT` applies to each main chart. `GENRE_LIMIT` applies to **each genre**, and explicit feed overrides can add shows. These settings are independent of the public demo’s limit of 20 shows and three episodes per show. `PER_PODCAST=0` skips generating individual episode Markdown and lets the feed reader process all available entries.

`COUNTRIES` controls content collection. Hugo renders its configured language sites, including any without current chart data. Use `make hugo-server HUGO_FAST=0` to preview the full local catalog. The faster preview omits the full search index and some recent-show lists.

When moving from an older checkout, refresh content and regenerate Markdown for each market you plan to serve. Shared show names and IDs now have distinct Hugo data keys. A fresh export avoids stale pages pointing to a previous key. [Preserve the local database](local-archive.md#what-to-open-and-back-up) first.

## Publish the right directory

Point each host at its own `site/public/<key>/`. Mirror only that directory to the corresponding web root. Check the home page, charts, categories, a show, the local API, sitemap and language links on each domain. Keep `data/` private. The optional [landing site](../site-landing/) is a separate country chooser.

For a new market, add the site JSON, locale definition, translation file, language table and API mount. Include matching page suffixes, country switcher support and any chart or genre mappings you need. Add the market to the example and tests when it is ready. The [theme guide](themes.md) covers changing the design independently of these settings.
