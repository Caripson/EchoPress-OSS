# Publish on GitHub Pages

[The project website](https://caripson.github.io/EchoPress-OSS/) and [the Swedish Podrin demo](https://caripson.github.io/EchoPress-OSS/demo/) are one deployment. The Hugo project in `pages/` renders the two EchoPress introductions and a Swedish directory using the Podrin theme. The build runs without AWS or a local archive.

## Run locally

Install Hugo Extended 0.148.2, Python 3.11 or newer, Make and Git. From the repository root, activate a virtual environment and run:

```sh
python -m pip install -r requirements-demo.txt
make demo-preview
```

Open [the English introduction](http://127.0.0.1:1314/), [den svenska introduktionen](http://127.0.0.1:1314/sv/) or [the demo](http://127.0.0.1:1314/demo/). The server binds to loopback. Restart the command to refresh the live data.

For a static build with a project path, use:

```sh
make demo PAGES_BASE_URL=https://example.org/my-project/
```

Only publish `build/pages/`. Never serve the checkout or the parent `build/` folder.

## Try the Podrin player

Open a show from the chart, a category or the search results. The bottom bar starts with the latest episode. Select another title to switch episodes. Use the up arrow to open the full player with its cover, progress bar, speed and skip controls. On a keyboard, Escape closes the full player.

Playback starts on demand. The browser requests artwork from Apple and audio from the publisher. Podrin saves playback speed and the last playback position in the browser’s local storage. With JavaScript disabled, each episode has a native audio control.

## Project screenshots and guides

The English and Swedish project pages introduce Johan Caripson, [custom themes](themes.md), [the local archive](local-archive.md) and [multilingual builds](multisite.md). The language selector reads five sets of labels from the multisite theme. Selecting a language there previews the interface. The live demo remains Swedish.

The [device gallery](../pages/layouts/partials/themes.html) shows real browser captures of the public demo. They are static illustrations. The charts below the gallery and in the demo update weekly. To refresh the images, capture the home page at 1792 × 1008, a show with its mini player at 820 × 1110 and an expanded player at 393 × 852 CSS pixels. Use a clean browser context, wait for covers to load and save optimized WebP files as `pages/static/images/podrin-{imac,ipad,iphone}.webp`. Hugo generates smaller previews. Frame styling lives in `pages/static/style.css`. Capture the two Paper previews from `make multisite-preview THEME=paper` at 1180 × 800 CSS pixels on ports 1320 and 1321. The files are `paper-se.webp` and `paper-us.webp`.

## Deploy a fork

1. Edit `params.repository` in [pages/hugo.toml](../pages/hugo.toml) and the clone command in [the project template](../pages/layouts/partials/project.html) for your fork.
2. In your GitHub repository, open **Settings → Pages** and choose **GitHub Actions** as the source. Keep the workflow on the default branch. The included workflow uses `main`.
3. Open **Actions → Publish EchoPress → Run workflow** on `main`. GitHub supplies the deployment URL and short-lived permissions. No personal token, cloud bucket or custom domain is required.
4. Check the deployment URL, `demo/`, a podcast page and `sitemap.xml`. For a custom domain, rerun the workflow after configuring DNS and HTTPS.

The [workflow](../.github/workflows/pages.yml) runs at 05:17 UTC every Monday and on relevant pushes to `main`. The start time can vary with runner availability. A maintainer can dispatch an extra build manually.

GitHub can [disable scheduled workflows after 60 days of repository inactivity](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) in public repositories. If the date on the chart stops changing, check the last Actions run. Use **Enable workflow** and **Run workflow** if needed.

## Data and validation

The generator calls EchoPress chart discovery for the Swedish top 20 and resolves each feed. It consults the Swedish override and exclusion files. It does not expand genre charts or add other shows from the override file. A missing feed, duplicate or unplayable episode can reduce the total.

- [echopress/demo.py](../echopress/demo.py) restricts feed downloads and redirects to approved HTTPS hosts. It extracts up to three entries per show, strips HTML from excerpts and skips duplicate audio entries. Feed downloads are limited to 16 MiB each.
- [scripts/build_pages.py](../scripts/build_pages.py) renders a fresh temporary Hugo source tree. It reads only the language names, locales and selected interface strings for the language preview. It copies only the listed Podrin partials, the Swedish translations, two SVGs, CSS and JavaScript from `site/`. No feed caches, transcripts, API exports, secret files or previous project outputs are used.
- [scripts/check_pages.py](../scripts/check_pages.py) checks the page set, sitemap, metadata, structured data, internal links, search index, player controls, artwork and audio sources before the upload. A build with fewer than ten playable shows fails to protect the last good deployment from a widespread upstream outage.
- The deployment job receives the validated Pages artifact. It is the only Pages job with permission to deploy. No repository write permission is needed.

Show pages are part of a moving chart. A show that leaves the chart disappears on the next deployment. The custom 404 page links back to the current chart.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Missing shows | Check the publisher feed, its HTTPS redirect destinations and the Swedish exclusions. Review new providers before updating `FEED_HOSTS`. |
| No chart | Verify access to Apple Podcasts from the runner and retry a manual build. Failed builds leave the published site in place. |
| Broken subpath links | Pass the complete URL to `PAGES_BASE_URL`. In Actions, this value comes from `actions/configure-pages`. |
| No audio | Publishers can restrict hosting or remove an episode. Use the Apple Podcasts link on the show page. |
| No Pages deployment | Verify the Pages source, the workflow run and the `github-pages` environment rules. |

The sitemap includes the two project introductions, the demo homepage, the chart, categories and the current show pages. Every indexable page has a canonical URL. The two introductions reference each other with `hreflang`. A project-level `robots.txt` is published for standalone hosting. On GitHub project sites, crawlers read the file at the host root. Use the absolute [sitemap URL](https://caripson.github.io/EchoPress-OSS/sitemap.xml) when submitting this site to a search engine.
