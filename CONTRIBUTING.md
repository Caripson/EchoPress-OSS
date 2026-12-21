# Contributing to EchoPress

Bug reports, translations, documentation and code changes are welcome. Use the [issue tracker](https://github.com/Caripson/EchoPress-OSS/issues) to explain a reproducible problem or discuss a larger design change. Keep discussion respectful and focused on the work. Use [private reporting](SECURITY.md) for security issues.

## Set up a checkout

Fork the repository, clone your fork and create a topic branch. Install Python 3.11 or newer and Hugo Extended 0.148.2, then run these commands from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make ci
```

The test suite uses synthetic data. Hugo integration tests render to a temporary directory on a project subpath. For a live preview, run `make demo-preview` and open [the local site](http://127.0.0.1:1314/). Use `make format` to apply the Python style.

## Try a theme or translation

Run `make multisite-preview` for the local Podrin catalog or `make multisite-preview THEME=paper` for a second design. No feed downloads are needed. See [themes](docs/themes.md) and [language settings](docs/multisite.md). Keep translations in the market files under `site/i18n/`. The tests build both designs with one shared and five local feeds. Include desktop and mobile screenshots with visual changes.

## Test the player

The browser tests use the shared Podrin templates and a short WAV file generated in memory. Playwright serves every request locally. CI runs the tests with Python 3.13 on desktop and phone layouts.

```sh
python -m pip install -r requirements-browser.txt
python -m playwright install --only-shell chromium
make test-player
```

With Google Chrome already installed, you can skip the browser download and run `PLAYWRIGHT_CHROMIUM_CHANNEL=chrome make test-player`. For manual checks, open a show in the demo. Play a second episode, expand the player with the up arrow, and check the cover, playback speed and seeking in both orientations.

## Find the right files

- Update discovery or RSS handling in `echopress/charts.py` and `echopress/feeds.py`. Add regression tests using synthetic feeds and stubbed HTTP.
- Edit the two project introductions in `pages/content/_index.md` and `pages/content/sv.md`. The demo templates are in `pages/layouts/demo/`.
- Keep the demo limits in `echopress/demo.py` separate from the multisite defaults. When adding a feed provider, review its HTTPS host and any redirect destinations.
- Edit the shared player in `site/layouts/partials/episode-player.html`, `site/layouts/partials/full-player.html`, `site/static/js/site.js` and `site/static/css/site.css`. Check the multisite theme with `make build` and the public demo with `make demo`.

## Send a pull request

1. Keep the change focused. Use a short commit subject such as `fix: skip empty RSS entries`.
2. Include tests for success, edge cases and failures. Explain how to reproduce the issue and how you checked the fix.
3. For interface changes include desktop and phone screenshots. Check keyboard navigation and a page under a URL prefix.
4. Run `make ci` and check `git diff --cached --stat`. Exclude feed dumps, credentials, personal information, archives and build output.
5. Link any relevant issue and describe migrations or configuration changes. Only contribute work you can share under the [project license](LICENSE).
