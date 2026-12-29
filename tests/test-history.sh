#!/bin/bash
# test-history.sh - Tests for scan history, the scan lock and notifications
# Run: just test   (or: bash tests/test-history.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
source "$TEST_DIR/fakes.sh"

echo "Records:"
run_scan good SNAPHATCH_SOURCE=command FAKE_PAGES="r w" -- "my name"
check "success: status"        same "$(record good STATUS)" done
check "success: source"        same "$(record good SOURCE)" command
check "success: file"          same "$(record good FILE)" "$OUT/my name.pdf"
check "success: file exists"   [ -f "$OUT/my name.pdf" ]
check "success: sides, blanks" same "$(record good SIDES) $(record good BLANKS)" "2 1"
check "success: times"         [ "$(record good END)" -ge "$(record good START)" ]
check "success: name"          same "$(record good NAME)" "my name"
check "success: keeps a log"   grep -q '^Done: ' "$HISTORY/good/log"

run_scan empty FAKE_PAGES= --
check "empty feeder: recorded" same "$(record empty STATUS): $(record empty ERROR)" "failed: No pages scanned (feeder empty?)"
check "empty feeder: source"   same "$(record empty SOURCE)" command

run_scan jam FAKE_PAGES="r g" FAKE_SCAN_EXIT=6 -- jam
check "jam: status"            same "$(record jam STATUS)" failed
check "jam: points to the kept file" same "$(record jam FILE)" "$OUT/failed/jam.pdf"
run_scan up PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=x FAKE_BAD_UPLOADS=1 -- up
check "failed upload: points to the kept file" same "$(record up STATUS) $(record up FILE)" "failed $OUT/failed/up.pdf"
run_scan sent PAPERLESS_URL=https://p.example PAPERLESS_TOKEN=x -- sent
check "Paperless: delivery, no local file" same "$(record sent STATUS) $(record sent DELIVERY) $(record sent FILE)" "done paperless-api "
check "the token is in no record or log" not grep -rq 'Token x' "$HISTORY"

echo "Lock:"
mkdir -p "$WORK/state/snaphatch"
exec 8> "$WORK/state/snaphatch/lock"
flock -n 8
run_scan busy FAKE_SERVICE_ACTIVE=0 --
check "second scan is refused"  grep -qx 'Error: A scan is already running' "$WORK/busy-out"
check "and recorded"            same "$(record busy STATUS)" failed
check "without stopping the button service" not grep -q stop "$WORK/busy-systemctl"
check "without using the scanner" [ ! -e "$WORK/busy-scanimage-args" ]
exec 8>&-
run_scan click1 FAKE_CLICK_WAIT=5 -- click1
run_scan click2 -- click2
check "an unanswered notification doesn't block the next scan" same "$(record click2 STATUS)" done

echo "Interrupted:"
export WORK TEST_DIR HISTORY
export -f scan_env
setsid bash -c 'scan_env stop FAKE_PAGES="r g" FAKE_SCAN_HANG=30 -- stop' > "$WORK/stop-out" 2>&1 &
PID=$!
for _ in $(seq 100); do [ -e "$WORK/stop-hanging" ] && break; sleep 0.1; done
check "while scanning: running, with its process" same "$(record stop STATUS) $(record stop PID)" "running $PID"
kill -TERM -- "-$PID"
sleep 0.3
kill -TERM -- "-$PID" 2>/dev/null # systemd repeats it
wait "$PID"
check "stopped: keeps the scanned pages" [ -f "$OUT/failed/stop.pdf" ]
check "stopped: recorded"                same "$(record stop STATUS) $(record stop FILE)" "failed $OUT/failed/stop.pdf"
check "stopped: cleans up its working folder" [ -z "$(ls -A "$WORK/cache/snaphatch")" ]

echo "Notifications:"
run_scan show FAKE_CLICK=folder -- "a b"
wait_for "$WORK/show-opened" ShowItems
check "Show in folder selects the file" grep -qxF "file://${OUT// /%20}/a%20b.pdf" "$WORK/show-opened"
run_scan open FAKE_CLICK=open -- "a b"
wait_for "$WORK/open-opened" xdg-open
check "Open opens the file, not overwriting the first" grep -qxF "$OUT/a b-2.pdf" "$WORK/open-opened"
check "names the file"  grep -qF 'Saved a b-2.pdf' "$WORK/open-notify"
run_scan quiet NOTIFICATIONS=errors -- quiet
check "errors only: silent when it works" [ ! -e "$WORK/quiet-notify" ]
run_scan loud NOTIFICATIONS=errors FAKE_PAGES= -- loud
check "errors only: shows an error"       same "$(grep -c 'Scan Failed' "$WORK/loud-notify")/$(wc -l < "$WORK/loud-notify")" 1/1
run_scan mute NOTIFICATIONS=none FAKE_PAGES= -- mute
check "none: silent"                      [ ! -e "$WORK/mute-notify" ]

finish
