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

## Find the right files

- Update discovery or RSS handling in `echopress/charts.py` and `echopress/feeds.py`. Add regression tests using synthetic feeds and stubbed HTTP.
- Edit the two project introductions in `pages/content/_index.md` and `pages/content/sv.md`. The demo templates are in `pages/layouts/demo/`.
- Keep the demo limits in `echopress/demo.py` separate from the multisite defaults. When adding a feed provider, review its HTTPS host and any redirect destinations.
- Test the original directory theme with `make build`. Its source is in `site/`.

## Send a pull request

1. Keep the change focused. Use a short commit subject such as `fix: skip empty RSS entries`.
2. Include tests for success, edge cases and failures. Explain how to reproduce the issue and how you checked the fix.
3. For interface changes include desktop and phone screenshots. Check keyboard navigation and a page under a URL prefix.
4. Run `make ci` and check `git diff --cached --stat`. Exclude feed dumps, credentials, personal information, archives and build output.
5. Link any relevant issue and describe migrations or configuration changes. Only contribute work you can share under the [project license](LICENSE).
