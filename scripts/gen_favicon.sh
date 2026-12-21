#!/usr/bin/env bash
set -euo pipefail

# Generate multi-size favicon.ico from site/static/favicon.svg
# Tries: rsvg-convert, inkscape, or ImageMagick directly

SRC="site/static/favicon.svg"
OUT_DIR="site/static"
PUB_DIR="site/public"
TMP_DIR="$(mktemp -d)"
SIZES=(16 32 48 64 128 256)

cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT

if [[ ! -f "$SRC" ]]; then
  echo "Missing $SRC" >&2
  exit 1
fi

have() { command -v "$1" >/dev/null 2>&1; }

render_svg() {
  local size="$1"; local out="$2";
  if have rsvg-convert; then
    rsvg-convert -w "$size" -h "$size" -o "$out" "$SRC"
  elif have inkscape; then
    inkscape "$SRC" --export-type=png -w "$size" -h "$size" --export-filename="$out" >/dev/null 2>&1
  elif have magick; then
    magick -density 384 "$SRC" -background none -resize ${size}x${size} "$out"
  elif have convert; then
    convert -density 384 "$SRC" -background none -resize ${size}x${size} "$out"
  else
    echo "No SVG rasterizer found (need rsvg-convert, inkscape, or ImageMagick)." >&2
    exit 2
  fi
}

echo "Generating PNGs: ${SIZES[*]}px"
PNGS=()
for s in "${SIZES[@]}"; do
  png="$TMP_DIR/favicon-${s}.png"
  render_svg "$s" "$png"
  PNGS+=("$png")
done

echo "Creating ICO: $OUT_DIR/favicon.ico"
if have magick; then
  magick "${PNGS[@]}" "$OUT_DIR/favicon.ico"
elif have convert; then
  convert "${PNGS[@]}" "$OUT_DIR/favicon.ico"
else
  echo "ImageMagick (magick/convert) required to assemble ICO." >&2
  exit 3
fi

if [[ -d "$PUB_DIR" ]]; then
  cp "$OUT_DIR/favicon.ico" "$PUB_DIR/favicon.ico"
  echo "Copied to $PUB_DIR/favicon.ico for preview."
fi

echo "Done."
