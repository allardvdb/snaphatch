#!/bin/bash
# test-outputs.sh - Tests for what each profile setting produces
# Run: just test   (or: bash tests/test-outputs.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
source "$TEST_DIR/fakes.sh"

# Two sheets: red with a blank back, then green with a blue back
STACK="r w g b"
# scan_as RUN LINE... - scan STACK with a profile holding these lines
scan_as() {
    local run=$1; shift
    profile "$run" "$@" "OUTPUT_DIR=$WORK/out $run"
    run_scan "$run" FAKE_PAGES="$STACK" -- --profile "$run" x
}
made() { (cd "$WORK/out $1" 2>/dev/null && ls | paste -sd ' '); }
pdf_pages() { pdfinfo "$1" 2>/dev/null | awk '/^Pages:/{print $2}'; }
# colors FILE - which colored blocks an image holds, top to bottom
colors() {
    local h y c out=""
    h=$(magick identify -format %h "$1")
    for y in $(seq 130 307 "$h"); do
        c=$(magick "$1" -format "%[fx:round(p{110,$y}.r)]%[fx:round(p{110,$y}.g)]%[fx:round(p{110,$y}.b)]" info:)
        case $c in 100) out+=r;; 010) out+=g;; 001) out+=b;; 111) out+=w;; *) out+="?";; esac
    done
    echo "$out"
}

echo "Splitting (blank back removed):"
for f in pdf tiff text; do
    for s in batch sheet side; do scan_as "$f-$s" FORMAT=$f SPLIT=$s; done
done
for f in jpg png; do
    for s in sheet side; do scan_as "$f-$s" FORMAT=$f IMAGE_SPLIT=$s JPEG_QUALITY=95; done
done
for f in pdf tiff text; do
    ext=${f/text/txt}
    check "$f by batch: one file"    same "$(made $f-batch)" "x.$ext"
    check "$f by sheet: two files"   same "$(made $f-sheet)" "x-01.$ext x-02.$ext"
    check "$f by side: three files"  same "$(made $f-side)" "x-01.$ext x-02.$ext x-03.$ext"
done
for f in jpg png; do
    check "$f by sheet: two files"   same "$(made $f-sheet)" "x-01.$f x-02.$f"
    check "$f by side: three files"  same "$(made $f-side)" "x-01.$f x-02.$f x-03.$f"
    check "$f by sheet: front above back, sheets stay paired" \
        same "$(colors "$WORK/out $f-sheet/x-01.$f") $(colors "$WORK/out $f-sheet/x-02.$f")" "r gb"
    check "$f by side: in order" \
        same "$(for i in 1 2 3; do colors "$WORK/out $f-side/x-0$i.$f"; done | paste -sd ' ')" "r g b"
done
check "pdf by sheet: pages"   same "$(pdf_pages "$WORK/out pdf-sheet/x-01.pdf") $(pdf_pages "$WORK/out pdf-sheet/x-02.pdf")" "1 2"
check "tiff by batch: pages"  same "$(magick identify "$WORK/out tiff-batch/x.tiff" | wc -l)" 3
check "text: all pages read"  same "$(cat "$WORK/out text-batch/x.txt")" "text of 3 page(s)"
check "every file is recorded" same "$(record jpg-side FILE | wc -l)" 3
check "profile is recorded"   same "$(record jpg-side PROFILE)" jpg-side

echo "Odd stacks:"
STACK="r g b" scan_as odd FORMAT=jpg IMAGE_SPLIT=sheet
check "three sides: last sheet has only a front" same "$(colors "$WORK/out odd/x-01.jpg") $(colors "$WORK/out odd/x-02.jpg")" "rg b"
STACK="r g" scan_as front FORMAT=jpg IMAGE_SPLIT=sheet SIDES=front
check "front only: a file per sheet"  same "$(made front)" "x-01.jpg x-02.jpg"
check "front only: asks the scanner for fronts" grep -qx 'ADF Front' "$WORK/front-scanimage-args"
STACK="r" scan_as single FORMAT=jpg
check "a single image has no number"  same "$(made single)" x.jpg
STACK="r w" scan_as keep FORMAT=png SKIP_BLANK=false
check "blank sides can be kept"       same "$(made keep)" "x-01.png x-02.png"

echo "Settings:"
STACK=r
# A card of 60 x 40 mm at 100 dpi, tilted, on the scanner's gray-blue background
magick -size 866x1209 "xc:rgb(188,205,211)" -fill "rgb(20,20,20)" \
    -draw 'translate 430,200 rotate 3 rectangle -118,-79 118,79' "$WORK/pages/card.tiff"
STACK="card w" scan_as card FORMAT=png IMAGE_SPLIT=side SKIP_BLANK=false CROP=card RESOLUTION=100
STACK="card" scan_as auto FORMAT=png RESOLUTION=100
STACK=r scan_as a4 FORMAT=png CROP=a4
check "card: cut out and straight"  same "$(magick identify -format '%w %h' "$WORK/out card/x-01.png" |
    awk '{ print ($1 >= 234 && $1 <= 242 && $2 >= 156 && $2 <= 164) }')" 1
check "card: not left to the driver"  not grep -qE 'swcrop|swdeskew' "$WORK/card-scanimage-args"
check "card: a page without one stays whole" same "$(magick identify -format '%w %h' "$WORK/out card/x-02.png")" "220 307"
check "card: and that is noted"       grep -q 'no clear edges' <(record card NOTE)
check "auto: does the same"           same "$(magick identify -format '%wx%h' "$WORK/out auto/x.png")" \
    "$(magick identify -format '%wx%h' "$WORK/out card/x-01.png")"
check "auto: not left to the driver"  not grep -qE 'swcrop|swdeskew' "$WORK/auto-scanimage-args"
check "a4: straightened by the driver" grep -q 'swdeskew=yes' "$WORK/a4-scanimage-args"
scan_as res FORMAT=jpg RESOLUTION=1200
check "resolution: nearest the scanner has" grep -qx 600 "$WORK/res-scanimage-args"
check "resolution: noted"                   grep -q '1200' <(record res NOTE)
scan_as dpi FORMAT=jpg RESOLUTION=150
check "resolution: in the file"             same "$(magick identify -format '%x %U' "$WORK/out dpi/x.jpg")" "150 PixelsPerInch"
scan_as ocr FORMAT=jpg OCR=true
check "OCR with images: text beside it"     same "$(made ocr)" "x.jpg x.txt"
scan_as lang OCR_LANGS=deu
check "OCR languages reach ocrmypdf"        grep -qx deu "$WORK/lang-ocrmypdf-args"
scan_as noocr OCR=false
check "PDF without OCR"                     [ -f "$WORK/out noocr/x.pdf" -a ! -e "$WORK/noocr-ocrmypdf-args" ]
scan_as turn FORMAT=jpg ROTATE=90
check "fixed turn"                          same "$(magick identify -format '%wx%h' "$WORK/out turn/x.jpg")" 307x220
profile named FORMAT=jpg 'NAME=Bills & co' 'FILENAME={profile} {date}' "OUTPUT_DIR=$WORK/named"
run_scan named -- --profile named
check "file name pattern"                   same "$(ls "$WORK/named")" "Bills & co $(date +%F).jpg"
run_scan slash -- "a/b"
check "a slash can't leave the folder"      [ -f "$OUT/a-b.pdf" ]
ODD='50% [x] a:b "q" é'
run_scan odd -- --profile named "$ODD"
check "awkward characters in a name"        [ -f "$WORK/named/$ODD.jpg" ]
run_scan oddfail FAKE_PAGES="r g" FAKE_SCAN_EXIT=6 -- "$ODD"
check "also when it is kept after a jam"    same "$(record oddfail FILE)" "$OUT/failed/$ODD.pdf"
run_scan oddup PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=t -- "$ODD"
check "also when uploading"                 grep -qF 'filename="50% [x] a:b \"q\" é.pdf"' "$WORK/oddup-curl-args"

echo "Not overwriting:"
scan_as twice FORMAT=jpg; first=$(md5sum < "$WORK/out twice/x.jpg")
STACK=g scan_as twice FORMAT=jpg
check "a used name gets -2"      same "$(made twice)" "x-2.jpg x.jpg"
check "the first is untouched"   same "$(md5sum < "$WORK/out twice/x.jpg")" "$first"

echo "Failing:"
profile ro FORMAT=jpg OUTPUT_DIR=/proc/nope
run_scan ro FAKE_PAGES="r g" -- --profile ro ro
check "unwritable folder: files are kept"   [ -f "$OUT/failed/ro-01.jpg" -a -f "$OUT/failed/ro-02.jpg" ]
check "unwritable folder: recorded"         same "$(record ro STATUS) $(record ro FILE | wc -l)" "failed 2"
scan_as bad FORMAT=gif
check "invalid profile: refused"            grep -q '^Error: profile: FORMAT' "$WORK/bad-out"
check "invalid profile: no paper is fed"    [ ! -e "$WORK/bad-scanimage-args" ]
run_scan gone -- --profile gone
check "missing profile: refused, recorded"  same "$(record gone ERROR)" "Error: no such profile: gone"

echo "Paperless:"
profile pl FORMAT=png DELIVERY=paperless-api
run_scan pl PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=t FAKE_PAGES="r g b" FAKE_BAD_UPLOADS=2 -- --profile pl pl
check "each file is uploaded"          same "$(grep -c '^document=' "$WORK/pl-curl-args")" 3
check "only the failed one is kept"    same "$(record pl FILE)" "$OUT/failed/pl-02.png"
profile unset DELIVERY=paperless-api
run_scan unset -- --profile unset
check "Paperless not set up: refused before scanning" [ ! -e "$WORK/unset-scanimage-args" ]
profile local FORMAT=jpg DELIVERY=folder "OUTPUT_DIR=$WORK/local"
run_scan local PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=t -- --profile local l
check "a folder profile stays local"   [ -f "$WORK/local/l.jpg" -a ! -e "$WORK/local-curl-args" ]

finish
