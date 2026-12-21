# Repository guidelines

EchoPress is a Python and Hugo project. Use the Makefile from the repository root. Read the [contribution guide](CONTRIBUTING.md) before editing.

## Layout

- `echopress/` contains chart discovery, RSS parsing, scheduling, exports and the CLI.
- `pages/` is the bilingual project site and bounded Swedish GitHub Pages demo. Keep it separate from generated multisite data.
- `site/` and `site-landing/` are the larger Podrin examples. Market settings live under `data/sites/`.
- `scripts/` holds local tooling. Add corresponding tests under `tests/` and documentation under `docs/`.

## Commands

- Run `make ci` to lint, check formatting and run tests. Use `make format` to apply Python formatting.
- Install Hugo Extended 0.148.2 for integration tests. Run `make demo-preview` for the live demo and `make build` for the multisite theme.
- See [the Pages guide](docs/pages.md) and [the pipeline guide](docs/pipeline.md) for different build and deployment paths.

## Conventions

Use UTF-8 and LF. Use two spaces for web assets and configuration, Black for Python and tabs in Makefile recipes. Use kebab-case for web assets and snake_case for Python. Use conventional commit subjects and focused pull requests.

Maintain deterministic tests for happy paths, edge cases and errors. Aim for 80% line and branch coverage on new modules. Include screenshots for visual changes.

Never commit credentials, private URLs, real personal data in fixtures, generated archives, media, virtual environments or local configuration. Use `.env.local` and update `.env.example` with empty settings. Check third-party licenses before adding dependencies.
