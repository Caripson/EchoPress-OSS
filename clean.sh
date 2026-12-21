#!/usr/bin/env bash
# Remove local build artifacts and cached content that can be regenerated.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

TARGETS=(
  "build"
  "site/public"
  "public"
  "site-landing/public"
  "site/cache/rss"
)

for path in "${TARGETS[@]}"; do
  abs_path="$ROOT_DIR/$path"
  if [ -e "$abs_path" ]; then
    rm -rf "$abs_path"
    echo "Removed $path"
  else
    echo "Skipped $path (not found)"
  fi
done
