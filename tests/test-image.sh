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

echo "Cards:"
# card FILE COLOR ANGLE - a scan at 150 dpi of a card of 85.6 x 54 mm (506 x 319
# pixels) with a line across its middle: gray-blue behind it, a soft shadow around it
card() {
    local shape="translate 640,300 rotate $3 roundrectangle -253,-159.5 253,159.5 18,18"
    magick -size 1299x1813 "xc:rgb(188,205,211)" \
        \( +clone -fill 'gray(35%)' -draw "$shape" -blur 0x5 \) -compose darken -composite \
        -fill "$2" -draw "$shape" -fill 'gray(55%)' \
        -draw "translate 640,300 rotate $3 rectangle -253,-1 253,1" \
        -density 150 -units PixelsPerInch -depth 8 "$1"
}
# line_at IMAGE X - height of the line in the 20 columns from X
line_at() {
    magick "$1" -crop "20x44+$2+$(($(magick identify -format %h "$1") / 2 - 22))" +repage -colorspace Gray \
        -scale 1x! -compress none pgm:- | awk 'NR > 3 { for (i = 1; i <= NF; i++) v[n++] = $i }
            END { ref = v[2]; for (i = 0; i < n; i++) { d = v[i] - ref; d = d < 0 ? -d : d; w += d; s += d * i } print w ? s / w : "none" }'
}
straight() {  # IMAGE - the line drops less than 0.3 degrees from left to right
    awk -v a="$(line_at "$1" 40)" -v b="$(line_at "$1" 440)" 'BEGIN { if (a == "none" || b == "none") exit 1; d = (b - a) / 400 * 57.3; exit !(d < 0.3 && d > -0.3) }'
}
card_size() {  # IMAGE - within 1 mm (6 pixels) of a card, and not smaller than one by more than a pixel or two
    magick identify -format '%w %h' "$1" | awk '{ exit !($1 >= 504 && $1 <= 512 && $2 >= 317 && $2 <= 325) }'
}
for angle in -15 -1.5 0 6; do
    for color in white 'gray(12%)'; do
        card "$WORK/card.tiff" "$color" "$angle"
        fix_edges "$WORK/card.tiff" 150 true
        size=$(magick identify -format '%wx%h' "$WORK/card.tiff")
        check "$color, tilted $angle: cut to size ($size)" card_size "$WORK/card.tiff"
        check "$color, tilted $angle: straight"            straight "$WORK/card.tiff"
    done
done
card "$WORK/faded.tiff" 'gray(12%)' 6
magick "$WORK/faded.tiff" \( -size 1299x1813 "xc:rgb(188,205,211)" \
    \( -size 1299x1813 xc:black -fill white -draw 'rectangle 400,0 690,180' -blur 0x25 \) \
    -alpha off -compose CopyAlpha -composite \) -compose over -composite -alpha off "$WORK/faded.tiff"
check "one side unclear: not seen by the edge check" same \
    "$(magick "$WORK/faded.tiff" -format '%[fx:abs(p{550,125}.g-.804)<.02]' info:)" 1
fix_edges "$WORK/faded.tiff" 150 true
check "one side unclear: still straight" straight "$WORK/faded.tiff"
check "keeps the resolution" same "$(magick identify -format '%x %U' "$WORK/card.tiff")" "150 PixelsPerInch"
card "$WORK/card.tiff" white 3; fix_edges "$WORK/card.tiff" 150 false
check "straighten off: cut only, corners whole" same \
    "$(magick identify -format '%w %h' "$WORK/card.tiff" | awk '{ print ($1 >= 520 && $1 < 550 && $2 >= 343 && $2 < 375) }')" 1
magick -size 1299x1813 "xc:rgb(188,205,211)" -density 150 "$WORK/none.tiff"
cp "$WORK/none.tiff" "$WORK/none-before.tiff"
check "no card: says so"         not fix_edges "$WORK/none.tiff" 150 true
check "no card: page left alone" cmp -s "$WORK/none.tiff" "$WORK/none-before.tiff"
card "$WORK/caption.tiff" 'gray(12%)' 1
cp "$WORK/caption.tiff" "$WORK/wide.tiff"
magick "$WORK/caption.tiff" -fill black -draw 'rectangle 600,600 680,625' "$WORK/caption.tiff"
magick "$WORK/wide.tiff" -fill black -draw 'rectangle 500,600 780,625' "$WORK/wide.tiff"
cp "$WORK/caption.tiff" "$WORK/corner.tiff"
magick "$WORK/corner.tiff" -fill black -draw 'rectangle 1000,200 1100,240' "$WORK/corner.tiff"
for f in caption wide; do
    fix_edges "$WORK/$f.tiff" 150 true
    check "$f below it: cut around both" \
        same "$(magick identify -format '%h' "$WORK/$f.tiff" | awk '{ print ($1 >= 485 && $1 < 520) }')" 1
done
check "things on two sides of it: page stays whole" not fix_edges "$WORK/corner.tiff" 150 true
# A sheet that starts at the edge of the scan: its text is the first thing seen
magick -size 1299x1813 "xc:rgb(188,205,211)" -fill white -draw 'rectangle 300,0 940,900' \
    -fill black -draw 'rectangle 340,45 900,860' -density 150 -units PixelsPerInch -depth 8 "$WORK/start.tiff"
fix_edges "$WORK/start.tiff" 150 true
check "a sheet that starts at the edge of the scan" same \
    "$(magick identify -format '%w %h' "$WORK/start.tiff" | awk '{ print ($1 >= 638 && $1 < 652 && $2 >= 895 && $2 < 915) }')" 1

finish
