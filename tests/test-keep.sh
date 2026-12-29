#!/bin/bash
# test-keep.sh - scanned pages are never lost, and a scan that can't work stops
# before paper is fed
# Run: just test   (or: bash tests/test-keep.sh)

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
source "$TEST_DIR/fakes.sh"
pages() { pdfimages -list "$1" 2>/dev/null | awk 'NR > 2' | wc -l; }
# there RUN - how many of the files in a run's record exist
there() { record "$1" FILE | while read -r f; do [ -s "$f" ] && echo ok; done | wc -l; }

echo "Interrupted while a page is being changed:"
# This magick writes half a file when it changes a page, and hangs
REAL=$(command -v magick)
mkdir "$WORK/half"
cat > "$WORK/half/magick" <<EOF
#!/bin/bash
if [[ "\$*" == *"-colorspace Gray"* || "\$*" == *-rotate* ]] && [[ "\${!#}" == *page-* ]]; then
    out=\${!#}
    head -c 200 "\$1" > "$WORK/part.\$\$"; cat "$WORK/part.\$\$" > "\${out#tiff:}"
    touch "$WORK/changing-\$RUN"; sleep 30; exit 1
fi
exec "$REAL" "\$@"
EOF
chmod +x "$WORK/half/magick"
export -f scan_env; export WORK TEST_DIR HISTORY
profile gray FORMAT=jpg COLOR=gray ROTATE=0
profile turned FORMAT=jpg COLOR=color ROTATE=90
for step in gray turned; do
    setsid bash -c "scan_env $step 'PATH=$WORK/half:$WORK/bin:$PATH' FAKE_PAGES='r g b' -- --profile $step $step" > "$WORK/$step-out" 2>&1 &
    pid=$!
    for _ in $(seq 100); do [ -e "$WORK/changing-$step" ] && break; sleep 0.1; done
    sleep 0.3
    kill -TERM -- -"$pid"; wait "$pid"
    check "$step: every page is kept" same "$(pages "$OUT/failed/$step.pdf")" 3
done

echo "Nowhere to save:"
profile nowhere FORMAT=jpg OUTPUT_DIR=/proc/nope
mv "$OUT" "$OUT.away"; touch "$OUT"
run_scan nowhere FAKE_PAGES="r g" -- --profile nowhere n
run_scan jam FAKE_PAGES="r g" FAKE_SCAN_EXIT=6 -- j
mv "$OUT" "$OUT.file"; mv "$OUT.away" "$OUT"
check "files stay in the work folder, recorded" same "$(there nowhere)" 2
check "pages too"                               same "$(there jam)" 2
check "the error says where"                    grep -qF "$WORK/cache/snaphatch/scan." <(record jam ERROR)
run_scan fine -- fine
check "an ordinary scan cleans up"              same "$(find "$WORK/cache/snaphatch" -maxdepth 1 -name 'scan.*' | wc -l)" 2

echo "A page that can't be read:"
printf 'II*\0broken' > "$WORK/pages/x.tiff"
run_scan broken FAKE_PAGES="r x g" FAKE_SCAN_EXIT=6 -- broken
check "the others are kept"     same "$(pages "$OUT/failed/broken.pdf")" 2
check "and it stays, recorded"  grep -q 'page-0002.tiff' <(record broken FILE)

echo "Long names:"
LONG=$(printf 'é%.0s' {1..200})
run_scan long -- "$LONG"
check "shortened and saved"     same "$(record long STATUS) $(find "$OUT" -maxdepth 1 -name 'éé*.pdf' | wc -l)" "done 1"
check "still whole characters"  iconv -f UTF-8 -t UTF-8 -o /dev/null <(record long FILE)

echo "Settings that can't work, refused before paper is fed:"
n=0
for bad in JPEG_QUALITY=high JPEG_QUALITY=0 "OCR_LANGS=eng nld" BLANK_THRESHOLD=few; do
    n=$((n + 1))
    run_scan "bad$n" "$bad" -- x
    check "$bad" bash -c "grep -q '^Error: .*${bad%%=*}' '$WORK/bad$n-out' && [ ! -e '$WORK/bad$n-scanimage-args' ]"
done
run_scan good JPEG_QUALITY=100 BLANK_THRESHOLD=.05 OCR_LANGS=eng+chi_sim -- good
check "good ones pass"          same "$(record good STATUS)" "done"

echo "Quality:"
quality() { magick identify -format '%Q' "$1"; }
for q in 10 90; do
    profile "q$q" FORMAT=jpg "JPEG_QUALITY=$q" "OUTPUT_DIR=$WORK/q"
    run_scan "q$q" -- --profile "q$q" "q$q"
    check "a profile's $q is used"      same "$(quality "$WORK/q/q$q.jpg")" "$q"
done
profile qnone FORMAT=jpg "OUTPUT_DIR=$WORK/q"
run_scan qnone -- --profile qnone qnone
check "85 without one"                  same "$(quality "$WORK/q/qnone.jpg")" 85
run_scan qenv JPEG_QUALITY=20 -- --profile q90 qenv
check "the environment wins"            same "$(quality "$WORK/q/qenv.jpg")" 20
profile qpdf "OUTPUT_DIR=$WORK/q"
run_scan qpdf -- --profile qpdf qpdf
check "60 for a PDF with OCR"           grep -qx 60 "$WORK/qpdf-ocrmypdf-args"
check "OCR gets a TIFF that may exceed 4 GB" same "$(od -An -tx1 -N4 "$WORK/qpdf-ocr-input" | tr -d ' ')" 49492b00

echo "Notifications:"
run_scan popup FAKE_CLICK_WAIT=30 -- popup
sleep 0.3
popup=$(pgrep -f "^/bin/bash $WORK/bin/notify-send.*Scan Complete" | tail -1)
kill -TERM "$popup"; sleep 0.3
check "a waiting one can be stopped"    not kill -0 "$popup" 2>/dev/null

echo "Paperless:"
profile plocr FORMAT=jpg OCR=true DELIVERY=paperless-api
run_scan plocr PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=sec=ret -- --profile plocr p
check "no separate text for images"     same "$(grep -c '^document=' "$WORK/plocr-curl-args")" 1
check "the token isn't an argument"     not grep -q 'sec=ret' "$WORK/plocr-curl-args"
check "but is sent"                     grep -qx 'Authorization: Token sec=ret' "$WORK/plocr-curl-headers"

finish
