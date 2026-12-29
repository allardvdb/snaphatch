#!/bin/bash
# test-poll.sh - Tests for how ../snaphatch-poll reads snaphatch-scan's output
#
# Sources snaphatch-poll (which then only defines its functions) and checks
# the parsing of `Done:` lines, the choice of error line, markup escaping and
# what happens when the scanner stops answering.
# No scanner needed.
# Run: just test   (or: bash tests/test-poll.sh)

set -u

TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../snaphatch-poll
source "$TEST_DIR/../snaphatch-poll"

PASS=0
FAIL=0

check() {
    local name=$1; shift
    if "$@"; then
        echo "  ok   $name"
        PASS=$((PASS + 1))
    else
        echo "  FAIL $name"
        FAIL=$((FAIL + 1))
    fi
}

# check_eq NAME EXPECTED ACTUAL
check_eq() {
    if [ "$2" = "$3" ]; then
        check "$1" true
    else
        check "$1" false
        echo "       expected: $2"
        echo "       got:      $3"
    fi
}

echo "Done line:"
check_eq "API mode file name" "scan-2026-10-29-132116.pdf" \
    "$(done_target "Done: scan-2026-10-29-132116.pdf (3 pages, 4.8M) uploaded to Paperless")"
check_eq "path with spaces" "/home/me/Documents/scanner-inbox/tax return 2025.pdf" \
    "$(done_target "Done: /home/me/Documents/scanner-inbox/tax return 2025.pdf (2 pages, 1.1M)")"
check_eq "only the Done line" "a b.pdf" \
    "$(done_target $'Scanned 2 page(s)\nDone: a b.pdf (2 pages, 900K)\nWaiting...')"

echo "Error line:"
check_eq "own message over server body" "Upload failed (HTTP 500)" \
    "$(error_message $'Uploading to Paperless...\nUpload failed (HTTP 500)\n<p>Server error</p>')"
check_eq "scanimage error via scan" "Error: scanimage exited with status 9" \
    "$(error_message $'scanimage: sane_start: Document feeder jammed\nError: scanimage exited with status 9')"
check_eq "falls back to any error line" "ocrmypdf: error: bad input" \
    "$(error_message $'Running OCR...\nocrmypdf: error: bad input')"
check_eq "generic when nothing matches" "Something went wrong during scanning" \
    "$(error_message 'Running OCR...')"

echo "Kept scan:"
check_eq "path from the error line" "/home/me/Documents/scanner-inbox/failed/my scan.pdf" \
    "$(kept_file $'Upload failed (HTTP 500)\nError: upload to Paperless failed (HTTP 500); scan kept as /home/me/Documents/scanner-inbox/failed/my scan.pdf')"
check_eq "nothing when not kept" "" \
    "$(kept_file $'Error: scanimage exited with status 9')"

echo "Removed pages:"
check_eq "removed: folder from the line" "/home/me/.local/state/snaphatch/removed" \
    "$(removed_dir $'Scanned 6 page(s)\nRemoved 3 blank page(s), kept in /home/me/.local/state/snaphatch/removed\nDone: a.pdf (3 pages, 1M)')"
check_eq "removed: path with spaces" "/home/me/my state/snaphatch/removed" \
    "$(removed_dir 'Removed 1 blank page(s), kept in /home/me/my state/snaphatch/removed')"
check_eq "removed: nothing when none removed" "" \
    "$(removed_dir $'Scanned 2 page(s)\nDone: a.pdf (2 pages, 1M)')"

echo "Markup:"
check_eq "escapes & < >" "Tom &amp; Jerry &lt;b&gt;.pdf" \
    "$(echo "Tom & Jerry <b>.pdf" | escape_markup)"

echo "A scanner that stops answering:"
STUCK=$(mktemp -d)
mkdir -p "$STUCK/bin"
printf '#!/bin/bash\necho "$*" >> "%s/poll-notify"\n' "$STUCK" > "$STUCK/bin/notify-send"
chmod +x "$STUCK/bin/notify-send"
USB_DEVICES="$STUCK/usb"
mkdir -p "$USB_DEVICES/3-1" "$USB_DEVICES/3-2"
echo "Some mouse" > "$USB_DEVICES/3-1/product"
printf 'ScanSnap S1500\n' > "$USB_DEVICES/3-2/product"
echo 04c5 > "$USB_DEVICES/3-2/idVendor"; echo 3 > "$USB_DEVICES/3-2/busnum"; echo 41 > "$USB_DEVICES/3-2/devnum"
printf '#!/bin/bash\necho "$*" >> "%s/resets"\n' "$STUCK" > "$STUCK/bin/usbreset"
cat > "$STUCK/bin/stuck" <<'EOF'
#!/bin/bash
[ -n "${SANE_DEBUG_FUJITSU:-}" ] && echo "[fujitsu] WARNING: Brain-dead scanner. Hitting with stick" >&2
echo "scanimage: open of device failed: Invalid argument" >&2; exit 1
EOF
cat > "$STUCK/bin/busy" <<'EOF'
#!/bin/bash
echo "[sanei_usb] sanei_usb_open: libusb complained: Resource busy" >&2; exit 1
EOF
chmod +x "$STUCK"/bin/{usbreset,stuck,busy}
# fails SCANIMAGE N - that many failed checks in a row, with this scanimage
fails() {
    cp "$STUCK/bin/$1" "$STUCK/bin/scanimage"
    printf '' > "$STUCK/resets"; printf '' > "$STUCK/poll-notify"
    scanner_answers
    for _ in $(seq "$2"); do PATH="$STUCK/bin:$PATH" scanner_failed >/dev/null; done
}
DEVICE=fake
fails stuck 1
check_eq "a stuck scanner is reset at once" "003/041" "$(cat "$STUCK/resets")"
check_eq "without bothering anyone yet" "" "$(cat "$STUCK/poll-notify")"
printf '' > "$STUCK/resets"
scanner_answers; cp "$STUCK/bin/busy" "$STUCK/bin/scanimage"; PATH="$STUCK/bin:$PATH" scanner_failed >/dev/null
cp "$STUCK/bin/stuck" "$STUCK/bin/scanimage"; PATH="$STUCK/bin:$PATH" scanner_failed >/dev/null
check_eq "also when only the second check shows it" "003/041" "$(cat "$STUCK/resets")"
fails stuck 9
check_eq "but not over and over" 1 "$(wc -l < "$STUCK/resets")"
fails stuck 12
check_eq "it says so, once, if that doesn't help" 1 "$(grep -c 'not responding' "$STUCK/poll-notify")"
fails busy 12
check_eq "one in use by another program is left alone" "" "$(cat "$STUCK/resets" "$STUCK/poll-notify")"
rm -rf "$STUCK"

echo "No supported scanner:"
# Run the poll script with a scanimage that lists nothing and a sleep that
# returns at once; it should give up after its retries and exit 0, so systemd
# doesn't restart it forever
FAKE=$(mktemp -d)
cat > "$FAKE/scanimage" <<EOF
#!/bin/sh
echo "\$*" >> "$FAKE/scanimage-calls"
EOF
printf '#!/bin/sh\nexit 0\n' > "$FAKE/sleep"
chmod +x "$FAKE/scanimage" "$FAKE/sleep"
env -u SCANNER_DEVICE SNAPHATCH_CONFIG="$FAKE/none.conf" PATH="$FAKE:$PATH" bash "$TEST_DIR/../snaphatch-poll" > "$FAKE/out" 2>&1
STATUS=$?
check_eq "exits 0" 0 "$STATUS"
check_eq "retries detection 15 times" 15 "$(grep -c '^-L$' "$FAKE/scanimage-calls")"
check "says why it stops" grep -q "not polling" "$FAKE/out"
rm -rf "$FAKE"

echo
echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
