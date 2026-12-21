#!/usr/bin/env bash
set -euo pipefail

PORT=${PORT:-8000}
PORT_LANDING=${PORT_LANDING:-8002}

# Timestamped logging
ts() { date "+%Y-%m-%d %H:%M:%S"; }
log() { echo "[$(ts)] $*"; }

# Prefix every output line from a command with a timestamp
run_with_timestamps() {
  # Use pipefail so failures in the left side propagate
  set -o pipefail
  ("$@") 2>&1 | while IFS= read -r line || [ -n "$line" ]; do
    echo "[$(ts)] $line"
  done
}

# Parse args
QUICK=${QUICK:-0}
JSON_MODE=${JSON_MODE:-0}
MULTISITE=${MULTISITE:-0}
LANDING_ONLY=${LANDING_ONLY:-0}
COUNTRY_ARG="${COUNTRY:-se}"
PORT_EN=${PORT_EN:-8000}
PORT_SV=${PORT_SV:-8001}
while [ $# -gt 0 ]; do
  case "$1" in
    --quick|-q)
      QUICK=1
      shift ;;
    --json)
      JSON_MODE=1
      shift ;;
    --multisite)
      MULTISITE=1
      shift ;;
    --landing|--landing-only)
      LANDING_ONLY=1
      shift ;;
    --country)
      COUNTRY_ARG="$2"
      shift 2 ;;
    *)
      shift ;;
  esac
done

# Never terminate a listener that this preview did not start.
case "$COUNTRY_ARG" in
  se|us|dk|no|fi) ;;
  *) echo "Unsupported site" >&2; exit 2 ;;
esac
if [ "$LANDING_ONLY" = "1" ]; then
  ports=("$PORT_LANDING")
elif [ "$MULTISITE" = "1" ]; then
  ports=("$PORT_EN" "$PORT_SV" "$PORT_LANDING")
else
  ports=("$PORT")
fi
python3 - "${ports[@]}" <<'PYPORTS'
import socket
import sys
listeners = []
for number in sys.argv[1:]:
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", int(number)))
        sock.listen()
    except (OSError, OverflowError, ValueError):
        sys.exit(f"Port {number} is unavailable. Set another preview port and retry.")
    listeners.append(sock)
PYPORTS

if [ "$LANDING_ONLY" = "1" ]; then
  # Build and serve only the landing site
  set -e
  LAND_OUT="build/landing"
  mkdir -p "$LAND_OUT"
  log "[2/2] Building landing site (www)"
  LAND_CFG="site-landing/local.toml"
  cat > "$LAND_CFG" <<EOF
baseURL = "http://127.0.0.1:$PORT_LANDING/"
[params]
  usURL = "http://127.0.0.1:${PORT_EN}/"
  seURL = "http://127.0.0.1:${PORT_SV}/"
EOF
  run_with_timestamps hugo -s site-landing --config hugo.toml,local.toml ${MINIFY:+--minify}
  rm -rf "$LAND_OUT"
  mkdir -p "$LAND_OUT"
  cp -a "site-landing/public/." "$LAND_OUT/"
  log "Open landing http://127.0.0.1:$PORT_LANDING"
  run_with_timestamps python3 -m http.server --bind 127.0.0.1 "$PORT_LANDING" -d "$LAND_OUT"
  exit 0
fi

if [ "$MULTISITE" = "1" ]; then
  # Multisite flow: build US and SE separately, copy outputs to dedicated dirs, serve both
  set -e
  LAND_OUT="build/multisite/landing"
  WWW_OUT="build/multisite/www"
  SE_OUT="build/multisite/se"
  mkdir -p "$LAND_OUT" "$WWW_OUT" "$SE_OUT"

  # Create a temporary Hugo override config for local domains
  LOCAL_CFG="site/local.multisite.toml"
  cat > "$LOCAL_CFG" <<EOF
[languages.us]
baseURL = "http://127.0.0.1:$PORT_EN/"
  [languages.us.params]
  hotJsonBase = "/hot-json"
[languages.se]
baseURL = "http://127.0.0.1:$PORT_SV/"
  [languages.se.params]
  hotJsonBase = "/hot-json"
EOF

  build_one() {
    local country="$1" lang="$2" outdir="$3"
    log "[2/7] Cleaning previous generated content for $country"
    rm -rf site/public
    rm -rf site/data/charts/*.json site/data/episodes/*.json || true
    rm -rf site/content/episodes || true
    rm -rf site/content/pod site/content/genres || true
    find site/content -maxdepth 1 -regex '.*/[0-9]+' -type d -exec rm -rf {} + || true

    if [ "$QUICK" = "1" ]; then
      log "[3/7] Generating content $country (quick: small charts, 3 episodes per show)"
      CHART_LIMIT=${CHART_LIMIT:-10}
      GENRE_LIMIT=${GENRE_LIMIT:-2}
      PER_PODCAST=${PER_PODCAST:-3}
    else
      log "[3/7] Generating content $country (full)"
      CHART_LIMIT=${CHART_LIMIT:-200}
      GENRE_LIMIT=${GENRE_LIMIT:-200}
      PER_PODCAST=${PER_PODCAST:-0}
    fi
    if [ -f Makefile ] && grep -q '^content:' Makefile; then
      SITE="$country" COUNTRY="$country" CHART_LIMIT="$CHART_LIMIT" GENRE_LIMIT="$GENRE_LIMIT" PER_PODCAST="$PER_PODCAST" run_with_timestamps make content
    else
      run_with_timestamps python3 -m echopress.cli discover --site "$country" --limit "$CHART_LIMIT" --genre-limit "$GENRE_LIMIT"
      run_with_timestamps python3 -m echopress.cli feeds-ingest --site "$country" --per-podcast "$PER_PODCAST"
      run_with_timestamps python3 -m echopress.cli episodes-md --site "$country" --per-podcast "$PER_PODCAST"
      run_with_timestamps python3 -m echopress.cli pod-pages --site "$country"
      run_with_timestamps python3 -m echopress.cli genre-pages --site "$country"
    fi

    log "[4/7] Building site for $country with local domain baseURLs"
    if [ -f Makefile ] && grep -q '^build:' Makefile; then
      HUGO_ARGS="--config hugo.toml,local.multisite.toml" run_with_timestamps make build MINIFY=${MINIFY:-1}
    else
      MIN=${MINIFY:-1}
      if [ "$MIN" = "1" ]; then
        run_with_timestamps hugo -s site --minify --config hugo.toml,local.multisite.toml
      else
        run_with_timestamps hugo -s site --config hugo.toml,local.multisite.toml
      fi
    fi

    log "[5/7] Copying output: site/public/$lang -> $outdir"
    rm -rf "$outdir" && mkdir -p "$outdir"
    cp -a "site/public/$lang/." "$outdir/"
  }

  # Build US then SE sequentially so data doesn't collide
  build_one us us "$WWW_OUT"
  build_one se se "$SE_OUT"

  # Build landing site with shared styles
  log "[6/7] Building landing site (www)"
  LAND_CFG="site-landing/local.toml"
  cat > "$LAND_CFG" <<EOF
baseURL = "http://127.0.0.1:$PORT_LANDING/"
[params]
  usURL = "http://127.0.0.1:$PORT_EN/"
  seURL = "http://127.0.0.1:$PORT_SV/"
EOF
  run_with_timestamps hugo -s site-landing --config hugo.toml,local.toml ${MINIFY:+--minify}
  rm -rf "$LAND_OUT"
  mkdir -p "$LAND_OUT"
  cp -a "site-landing/public/." "$LAND_OUT/"

  log "[7/7] Starting web servers for landing, www and se"
  log "Open landing http://127.0.0.1:$PORT_LANDING"
  log "Open US http://127.0.0.1:$PORT_EN and SE http://127.0.0.1:$PORT_SV"
  # Legacy compat: export hot JSON for both countries and copy into each out dir.
  SITE=us COUNTRY=us run_with_timestamps make compat-hot-json || true
  SITE=se COUNTRY=se run_with_timestamps make compat-hot-json || true
  mkdir -p "$WWW_OUT/hot-json/us" "$SE_OUT/hot-json/se"
  rsync -a "build/hot-json/us/" "$WWW_OUT/hot-json/us/" || true
  rsync -a "build/hot-json/se/" "$SE_OUT/hot-json/se/" || true

  python3 -m http.server --bind 127.0.0.1 "$PORT_LANDING" -d "$LAND_OUT" &
  PID_LAND=$!
  python3 -m http.server --bind 127.0.0.1 "$PORT_EN" -d "$WWW_OUT" &
  PID_EN=$!
  python3 -m http.server --bind 127.0.0.1 "$PORT_SV" -d "$SE_OUT" &
  PID_SV=$!
  trap 'kill "$PID_LAND" "$PID_EN" "$PID_SV" 2>/dev/null || true' EXIT
  wait
  exit 0
fi

if [ "$JSON_MODE" = "1" ]; then
  log "[2/4] Cleaning previous hot JSON output"
  rm -rf "build/hot-json/$COUNTRY_ARG" || true
else
  log "[2/5] Cleaning previous generated content and build output"
  # Remove built site
  rm -rf site/public
  # Remove generated data JSON
  rm -rf site/data/charts/*.json site/data/episodes/*.json || true
  # Remove old top-level episodes (legacy path)
  rm -rf site/content/episodes || true
  # Remove generated pod + genre content
  rm -rf site/content/pod site/content/genres || true
  # Remove generated per-podcast episode trees (numeric IDs at root of content)
  find site/content -maxdepth 1 -regex '.*/[0-9]+' -type d -exec rm -rf {} + || true
fi

# Copy local fixtures only if enabled
if [ "${USE_FIXTURES:-0}" = "1" ] && [ -d site/fixtures/episodes ]; then
  mkdir -p site/data/episodes
  cp -f site/fixtures/episodes/*.json site/data/episodes/ 2>/dev/null || true
fi

if [ "$JSON_MODE" = "1" ]; then
  log "[3/4] Generating hot JSON (SITE=$COUNTRY_ARG)"
  SITE="$COUNTRY_ARG" COUNTRY="$COUNTRY_ARG" run_with_timestamps make compat-incremental-json
else
  if [ "$QUICK" = "1" ]; then
  log "[3/5] Generating content (quick mode: small charts, 3 episodes per show)"
  CHART_LIMIT=${CHART_LIMIT:-10}
  GENRE_LIMIT=${GENRE_LIMIT:-2}
  PER_PODCAST=${PER_PODCAST:-3}
  if [ -f Makefile ] && grep -q '^content:' Makefile; then
    SITE="$COUNTRY_ARG" COUNTRY="$COUNTRY_ARG" CHART_LIMIT="$CHART_LIMIT" GENRE_LIMIT="$GENRE_LIMIT" PER_PODCAST="$PER_PODCAST" run_with_timestamps make content
  else
    # Fallback: run content steps directly via CLI
    log "Makefile/content missing - running discover/feeds/episodes/pages directly"
    run_with_timestamps python3 -m echopress.cli discover --site "$COUNTRY_ARG" --limit "$CHART_LIMIT" --genre-limit "$GENRE_LIMIT"
    run_with_timestamps python3 -m echopress.cli feeds-ingest --site "$COUNTRY_ARG" --per-podcast "$PER_PODCAST"
    run_with_timestamps python3 -m echopress.cli episodes-md --site "$COUNTRY_ARG" --per-podcast "$PER_PODCAST"
    run_with_timestamps python3 -m echopress.cli pod-pages --site "$COUNTRY_ARG"
    run_with_timestamps python3 -m echopress.cli genre-pages --site "$COUNTRY_ARG"
  fi
  else
  log "[3/5] Generating content (charts/feeds/episodes/pod/genres)"
  # Per Apple RSS constraints, realistic cap is ~200 per list.
  # Default to 200 for both overall and per-genre; allow override via env.
  CHART_LIMIT=${CHART_LIMIT:-200}
  GENRE_LIMIT=${GENRE_LIMIT:-200}
  export CHART_LIMIT GENRE_LIMIT
  log "Using limits: CHART_LIMIT=$CHART_LIMIT GENRE_LIMIT=$GENRE_LIMIT PER_PODCAST=${PER_PODCAST:-0} COUNTRY=$COUNTRY_ARG"
  if [ -f Makefile ] && grep -q '^content:' Makefile; then
    ECHOPRESS_VERBOSE=1 SITE="$COUNTRY_ARG" COUNTRY="$COUNTRY_ARG" run_with_timestamps make content
  else
    log "Makefile/content missing - running discover/feeds/episodes/pages directly"
    run_with_timestamps python3 -m echopress.cli discover --site "$COUNTRY_ARG" --limit "$CHART_LIMIT" --genre-limit "$GENRE_LIMIT"
    run_with_timestamps python3 -m echopress.cli feeds-ingest --site "$COUNTRY_ARG" --per-podcast "${PER_PODCAST:-0}"
    run_with_timestamps python3 -m echopress.cli episodes-md --site "$COUNTRY_ARG" --per-podcast "${PER_PODCAST:-0}"
    run_with_timestamps python3 -m echopress.cli pod-pages --site "$COUNTRY_ARG"
    run_with_timestamps python3 -m echopress.cli genre-pages --site "$COUNTRY_ARG"
  fi
  fi
fi
if [ "$JSON_MODE" = "1" ]; then
  log "[4/4] Serving hot JSON on port $PORT"
  log "Open http://localhost:$PORT/index.json"
  log "Directory: build/hot-json/$COUNTRY_ARG"
  run_with_timestamps python3 -m http.server --bind 127.0.0.1 "$PORT" -d "build/hot-json/$COUNTRY_ARG"
else
  log "[4/5] Building site"
  # For single-country preview, disable other languages so Hugo publishes at root
  if [ "$MULTISITE" = "0" ] && [ "$COUNTRY_ARG" = "us" ]; then
    LOCAL_LANG_CFG="site/local.lang.us.toml"
    cat > "$LOCAL_LANG_CFG" <<EOF
defaultContentLanguage = "us"
defaultContentLanguageInSubdir = false
disableLanguages = ["se", "dk", "no", "fi"]
[params]
  hotJsonBase = "/hot-json"
EOF
    EXTRA_HUGO_CONFIG="--config hugo.toml,local.lang.us.toml"
  elif [ "$MULTISITE" = "0" ] && [ "$COUNTRY_ARG" = "se" ]; then
    LOCAL_LANG_CFG="site/local.lang.se.toml"
    cat > "$LOCAL_LANG_CFG" <<EOF
defaultContentLanguage = "se"
defaultContentLanguageInSubdir = false
disableLanguages = ["us", "dk", "no", "fi"]
[params]
  hotJsonBase = "/hot-json"
EOF
    EXTRA_HUGO_CONFIG="--config hugo.toml,local.lang.se.toml"
  elif [ "$MULTISITE" = "0" ] && [ "$COUNTRY_ARG" = "dk" ]; then
    LOCAL_LANG_CFG="site/local.lang.dk.toml"
    cat > "$LOCAL_LANG_CFG" <<EOF
defaultContentLanguage = "dk"
defaultContentLanguageInSubdir = false
disableLanguages = ["se", "us", "no", "fi"]
[params]
  hotJsonBase = "/hot-json"
EOF
    EXTRA_HUGO_CONFIG="--config hugo.toml,local.lang.dk.toml"
  elif [ "$MULTISITE" = "0" ] && [ "$COUNTRY_ARG" = "no" ]; then
    LOCAL_LANG_CFG="site/local.lang.no.toml"
    cat > "$LOCAL_LANG_CFG" <<EOF
defaultContentLanguage = "no"
defaultContentLanguageInSubdir = false
disableLanguages = ["se", "us", "dk", "fi"]
[params]
  hotJsonBase = "/hot-json"
EOF
    EXTRA_HUGO_CONFIG="--config hugo.toml,local.lang.no.toml"
  elif [ "$MULTISITE" = "0" ] && [ "$COUNTRY_ARG" = "fi" ]; then
    LOCAL_LANG_CFG="site/local.lang.fi.toml"
    cat > "$LOCAL_LANG_CFG" <<EOF
defaultContentLanguage = "fi"
defaultContentLanguageInSubdir = false
disableLanguages = ["se", "us", "dk", "no"]
[params]
  hotJsonBase = "/hot-json"
EOF
    EXTRA_HUGO_CONFIG="--config hugo.toml,local.lang.fi.toml"
  fi
  # Allow disabling minification to reduce memory usage (export MINIFY=0)
  # and pass extra Hugo args via HUGO_ARGS, e.g., HUGO_ARGS="--gc"
  # Compose per-run Hugo args (avoid leaking previous shell HUGO_ARGS)
  BUILD_HUGO_ARGS=""
  if [ -n "${EXTRA_HUGO_CONFIG:-}" ]; then
    BUILD_HUGO_ARGS="$EXTRA_HUGO_CONFIG"
  fi
  if [ -f Makefile ] && grep -q '^build:' Makefile; then
    run_with_timestamps make build MINIFY=${MINIFY:-1} HUGO_ARGS="$BUILD_HUGO_ARGS"
  else
    # Fallback: call Hugo directly
    MIN=${MINIFY:-1}
    if [ "$MIN" = "1" ]; then
      run_with_timestamps hugo -s site --minify $BUILD_HUGO_ARGS
    else
      run_with_timestamps hugo -s site $BUILD_HUGO_ARGS
    fi
  fi

  # Legacy compat: export hot JSON for old local preview paths.
  log "[5/5] Exporting compat hot JSON and copying to site/public/hot-json/$COUNTRY_ARG"
  run_with_timestamps python3 -m echopress.cli api export --site "$COUNTRY_ARG"
  SITE="$COUNTRY_ARG" COUNTRY="$COUNTRY_ARG" run_with_timestamps make compat-hot-json
  mkdir -p "site/public/hot-json/$COUNTRY_ARG"
  rsync -a "build/hot-json/$COUNTRY_ARG/" "site/public/hot-json/$COUNTRY_ARG/"

  log "Starting Python web server on port $PORT"
  run_with_timestamps python3 -m http.server --bind 127.0.0.1 "$PORT" -d site/public
fi
