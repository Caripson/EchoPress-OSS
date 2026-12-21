# Make your own EchoPress theme

**EchoPress** collects podcast data and builds the site. **Podrin** is the included design. The [live demo](https://caripson.github.io/EchoPress-OSS/demo/) uses its search, cover artwork, charts, mini player and full-screen controls. **Paper** is a second example that replaces the home page and changes the typography and colors. Both use the same show URLs, feeds, languages and player.

## Compare the two examples

Complete the [quick start](../README.md#quick-start) through the dependency installation. Run `make multisite-preview` and open [the Swedish home page](http://127.0.0.1:1320/). Stop with Ctrl+C. Now start Paper.

```sh
make multisite-preview THEME=paper
```

Open the same address. Search for Radio Atlas, play the local sample and change countries. The new design applies to all five hosts. View the [Paper stylesheet](../site/themes/paper/assets/theme.css) and [home template](../site/themes/paper/layouts/partials/theme/home.html).

[![Paper showing Radio Atlas and the local US news show](../pages/static/images/paper-us.webp)](../pages/static/images/paper-us.webp)

## Start with one CSS file

Choose an unused directory name under `site/themes/`. The examples below use `studio`. Run these commands from the repository root.

```sh
mkdir -p site/themes/studio/assets
cat > site/themes/studio/assets/theme.css <<'CSS'
:root {
  --brand-primary: #14b8a6;
  --brand-secondary: #fbbf24;
  --color-bg: #071d21;
  --color-bg-card: #103239;
}
h1, h2, .section-title {
  font-family: Georgia, serif;
}
CSS
make multisite-preview THEME=studio
```

Hugo loads the selected theme’s `assets/theme.css` after the default styles. Edit the stylesheet and save to preview the result. You can also use `make build THEME=studio` with an existing catalog. Run `make build` without a theme to return to Podrin.

## Design a different home page

Create `site/themes/studio/layouts/partials/theme/home.html`. The optional partial receives the current Hugo home page as its context. This is a complete example.

```html
<section>
  <h1>{{ i18n "mosaic_title" }}</h1>
  {{ $country := .Site.Language.Params.country }}
  {{ with index .Site.Data.charts $country }}
    <ol>
      {{ range first 10 .podcasts }}
        {{ $url := printf "/pod/%v/%s/" .id (default "pod" .slug) }}
        <li><a href="{{ $url | relURL }}">{{ .name }}</a> · {{ .artistName }}</li>
      {{ end }}
    </ol>
  {{ else }}
    <p>{{ i18n "no_data" }}</p>
  {{ end }}
</section>
```

Restart the preview after adding a new template directory. To start from the complete Paper design, copy `site/themes/paper/` to a fresh theme directory and pass that directory name as `THEME`.

## What stays in place?

| Change | Edit |
| --- | --- |
| Color, typography, spacing and card layout | Your theme’s `assets/theme.css`. [Podrin’s CSS](../site/static/css/site.css) defines the existing variables and classes. |
| Home page content | The optional `layouts/partials/theme/home.html` in your theme. [Podrin’s home page](../site/layouts/index.html) is the fallback. |
| Site name, publisher and per-country settings | [site/hugo.toml](../site/hugo.toml) and the [site settings](../data/sites/). |
| Branding | Replace `site/static/logo.svg`, `logo-black.svg` and the favicons in your fork. |
| Language and menu text | The five [translation files](../site/i18n/). Use `i18n` in your templates so every edition follows the selected language. |
| Show and episode layout | The shared [show template](../site/layouts/pod/list.html) and [episode template](../site/layouts/podcast/single.html). |
| Player behavior | The [mini player](../site/layouts/partials/episode-player.html), [full player](../site/layouts/partials/full-player.html) and [shared JavaScript](../site/static/js/site.js). |

The [base template](../site/layouts/_default/baseof.html) keeps the header, search, footer, language links and metadata around your home page. The two optional theme files are enough for a new visual treatment. For deeper changes in your fork, keep player IDs, data attributes, translated control labels and the HTML episode list intact. Keep rendering plain text with Hugo’s default escaping.

The [Pages showcase](pages.md) has its own build and a fixed Podrin demo. Theme selection applies to `make build` and the multisite previews. The Pages workflow never copies arbitrary themes or your local catalog.

## Before publishing

Try mobile and desktop widths, a long title, a missing cover, an empty chart and the country switcher. Check keyboard navigation, search results, episode selection, playback speed, the full-screen player and the HTML fallback with JavaScript disabled. Use `make ci` to build both included themes against the offline fixture and [run the browser tests](../CONTRIBUTING.md#test-the-player) if you change the shared player.
