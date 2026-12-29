#!/bin/bash
# test-image.sh - Tests for pairing, turning and coloring pages (snaphatch-image.sh)
# Run: just test   (or: bash tests/test-image.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
source "$TEST_DIR/fakes.sh"
source "$TEST_DIR/../snaphatch-image.sh"

echo "Sheets:"
check "both sides: 1 and 2 share a sheet" same "$(sheet_of 1 both) $(sheet_of 2 both)" "1 1"
check "both sides: 3 starts the next"     same "$(sheet_of 3 both)" 2
check "front only: every page is a sheet" same "$(sheet_of 1 front) $(sheet_of 2 front)" "1 2"

echo "Angles:"
check "a half turn is the same on the back" same "$(partner_angle 180)" 180
check "a quarter turn is mirrored"          same "$(partner_angle 90) $(partner_angle 270)" "270 90"
check "no turn"                             same "$(partner_angle 0)" 0
check "both known: each keeps its own"      same "$(resolve_angles 0 180)" "0 180"
check "back follows the front"              same "$(resolve_angles 180 '')" "180 180"
check "front follows the back"              same "$(resolve_angles '' 90)" "270 90"
check "neither known: left alone"           same "$(resolve_angles '' '')" "0 0"

echo "Detecting:"
PATH_REAL=$PATH
PATH="$WORK/bin:$PATH"
check "reads the angle"            same "$(FAKE_ANGLE=180 detect_angle "$WORK/pages/r.tiff")" 180
check "nothing when it can't tell" same "$(detect_angle "$WORK/pages/r.tiff")" ""
sed -i 's/9\.1/1.2/' "$WORK/bin/tesseract"
check "nothing when unsure"        same "$(FAKE_ANGLE=180 detect_angle "$WORK/pages/r.tiff")" ""
PATH=$PATH_REAL

echo "Color:"
colorspace() { magick "$1" -format '%[colorspace] %k' info:; }
for mode in color gray bw auto; do cp "$WORK/pages/r.tiff" "$WORK/$mode.tiff"; apply_color "$WORK/$mode.tiff" "$mode"; done
cp "$WORK/pages/w.tiff" "$WORK/plain.tiff"; apply_color "$WORK/plain.tiff" auto
check "color stays"        same "$(colorspace "$WORK/color.tiff" | cut -d' ' -f1)" sRGB
check "gray"               same "$(colorspace "$WORK/gray.tiff" | cut -d' ' -f1)" Gray
check "black and white"    same "$(colorspace "$WORK/bw.tiff")" "Gray 2"
check "auto keeps color"   same "$(colorspace "$WORK/auto.tiff" | cut -d' ' -f1)" sRGB
check "auto turns gray"    same "$(colorspace "$WORK/plain.tiff" | cut -d' ' -f1)" Gray

finish
