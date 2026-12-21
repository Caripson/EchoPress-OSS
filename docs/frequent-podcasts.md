# Frequently updated shows

The primary scheduler uses global due rows and each feed’s `next_check_at`. See [the archive guide](archive-datalayer.md) for scheduling and [the pipeline](pipeline.md) for incremental refreshes.

The older compatibility export, `make compat-hot-json SITE=se`, also reads `site/config/frequent.se.yml`. It includes explicitly listed podcasts and shows with an episode published in the last 36 hours by default.

```yaml
podcasts:
  - id: "12345"
  - id: "67890"
```

The command writes to `build/hot-json/se/`. The GitHub Pages demo does not use this export.
