#!/usr/bin/env bash
set -euo pipefail

SITE="${SITE:-se}"
CHART_LIMIT="${CHART_LIMIT:-100}"
GENRE_LIMIT="${GENRE_LIMIT:-100}"
BATCH_LIMIT="${BATCH_LIMIT:-500}"
LIMIT="${LIMIT:-10000}"
RUN_HUGO_SERVER="${RUN_HUGO_SERVER:-0}"
HUGO_SERVER_BIND="${HUGO_SERVER_BIND:-127.0.0.1}"
HUGO_SERVER_PORT="${HUGO_SERVER_PORT:-1313}"
FORCE="${FORCE:-0}"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

RUN_ID="${LOCAL_SCALE_RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
STARTED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
RUN_DIR="data/state/runs/local_scale/${SITE}"
LOG_DIR="${RUN_DIR}/logs"
LOCK_DIR="${RUN_DIR}/scale-soak.lock"
mkdir -p "$LOG_DIR"
LOG_FILE="${LOG_DIR}/${RUN_ID}.log"

if mkdir "$LOCK_DIR" 2>/dev/null; then
  {
    echo "pid=$$"
    echo "run_id=$RUN_ID"
    echo "started_at=$STARTED_AT"
  } > "${LOCK_DIR}/owner"
else
  if [ "$FORCE" = "1" ]; then
    echo "[scale-soak] FORCE=1 removing existing lock file directory: $LOCK_DIR"
    rm -rf "$LOCK_DIR"
    mkdir "$LOCK_DIR"
    {
      echo "pid=$$"
      echo "run_id=$RUN_ID"
      echo "started_at=$STARTED_AT"
    } > "${LOCK_DIR}/owner"
  else
    echo "[scale-soak] A local scale run appears to be active: $LOCK_DIR"
    echo "[scale-soak] If this is a stale lock, rerun with FORCE=1. No processes are stopped."
    exit 2
  fi
fi

cleanup_lock() {
  rm -rf "$LOCK_DIR"
}
trap cleanup_lock EXIT

exec > >(tee -a "$LOG_FILE") 2>&1

echo "[scale-soak] site=$SITE run_id=$RUN_ID"
echo "[scale-soak] log=$LOG_FILE"
echo "[scale-soak] chart_limit=$CHART_LIMIT genre_limit=$GENRE_LIMIT batch_limit=$BATCH_LIMIT limit=$LIMIT"
echo "[scale-soak] This script performs one run only. Run it again manually after 24h or later."

make preflight SITE="$SITE" || true

make discover SITE="$SITE" CHART_LIMIT="$CHART_LIMIT" GENRE_LIMIT="$GENRE_LIMIT"
make feeds-bootstrap-due-if-needed SITE="$SITE" LIMIT="$LIMIT"
make feeds-ingest SITE="$SITE" BATCH_LIMIT="$BATCH_LIMIT"
make current-export SITE="$SITE"
# current-export can project legacy/current podcast rows into site membership.
# Bootstrap again so those rows get global feed_state without fetching RSS.
make feeds-bootstrap-due-if-needed SITE="$SITE" LIMIT="$LIMIT"
make api-export-seed SITE="$SITE"
make pages SITE="$SITE"

BUILD_STARTED_SECONDS="$(date +%s)"
HUGO_BUILD_OK=1
if ! make build SITE="$SITE"; then
  HUGO_BUILD_OK=0
fi
BUILD_FINISHED_SECONDS="$(date +%s)"
HUGO_BUILD_SECONDS="$((BUILD_FINISHED_SECONDS - BUILD_STARTED_SECONDS))"
FINISHED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

make local-scale-report \
  SITE="$SITE" \
  CHART_LIMIT="$CHART_LIMIT" \
  GENRE_LIMIT="$GENRE_LIMIT" \
  BATCH_LIMIT="$BATCH_LIMIT" \
  LOCAL_SCALE_RUN_ID="$RUN_ID" \
  LOCAL_SCALE_STARTED_AT="$STARTED_AT" \
  LOCAL_SCALE_FINISHED_AT="$FINISHED_AT" \
  HUGO_BUILD_OK="$HUGO_BUILD_OK" \
  HUGO_BUILD_SECONDS="$HUGO_BUILD_SECONDS"

if [ "$HUGO_BUILD_OK" != "1" ]; then
  echo "[scale-soak] Hugo build failed. Report was written before exiting."
  exit 1
fi

make local-scale-check SITE="$SITE"

RUN_COUNT="$(
  python3 - "$SITE" <<'PY'
import json
import sys
from pathlib import Path

site = sys.argv[1]
path = Path("data/state/runs/local_scale") / site / "latest.json"
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    data = {}
print(data.get("run_count", 0))
PY
)"

if [ "${RUN_COUNT:-0}" = "1" ]; then
  echo "[scale-soak] First/local scale run completed."
  echo "[scale-soak] Do not start the second run automatically. Run this same script again after 24h or when ready."
else
  echo "[scale-soak] Another local scale run completed."
  echo "[scale-soak] Run:"
  echo "  make local-scale-compare SITE=$SITE"
  echo "  make local-scale-check SITE=$SITE"
fi

if [ "$RUN_HUGO_SERVER" = "1" ]; then
  echo "[scale-soak] Starting Hugo server in foreground. Stop it manually with Ctrl+C."
  make hugo-server SITE="$SITE" HUGO_SERVER_BIND="$HUGO_SERVER_BIND" HUGO_SERVER_PORT="$HUGO_SERVER_PORT"
else
  echo "[scale-soak] To inspect locally, run:"
  echo "  make hugo-server SITE=$SITE HUGO_SERVER_BIND=$HUGO_SERVER_BIND HUGO_SERVER_PORT=$HUGO_SERVER_PORT"
fi
