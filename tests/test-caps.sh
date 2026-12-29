#!/bin/bash
# test-caps.sh - Tests for reading a scanner's capabilities (snaphatch-caps.sh)
# Run: just test   (or: bash tests/test-caps.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
export XDG_STATE_HOME="$WORK/state"
source "$TEST_DIR/../snaphatch-caps.sh"

PASS=0
FAIL=0
check() {
    local name=$1; shift
    if "$@"; then echo "  ok   $name"; PASS=$((PASS + 1)); else echo "  FAIL $name"; FAIL=$((FAIL + 1)); fi
}
parses() { [ "$(printf '%s\n' "$1" | parse_resolutions)" = "$2" ]; }
nearest() { [ "$(nearest_resolution "$1" "$2")" = "$3" ]; }

S1500='    --source ADF Front|ADF Back|ADF Duplex [ADF Front]
    --resolution 50..600dpi (in steps of 1) [600]
    --page-width 0..221.121mm (in steps of 0.0211639) [215.872]
    --swdeskew[=(yes|no)] [no] [advanced]
    --swcrop[=(yes|no)] [no] [advanced]
    --df-skew[=(yes|no)] [inactive]
    --side[=(yes|no)] [no] [read-only]
    --scan[=(yes|no)] [no] [hardware]'

echo "Resolutions:"
check "a range with a step"    parses "$S1500" "range 50 600 1"
check "a range without a step" parses '    --resolution 100..1200dpi [300]' "range 100 1200 1"
check "a list"                 parses '    --resolution 150|200|300|600dpi [300]' "list 150 200 300 600"
check "none"                   parses '    --mode Color [Color]' ""
check "above the maximum"      nearest "range 50 600 1" 1200 600
check "below the minimum"      nearest "range 50 600 1" 20 50
check "supported as it is"     nearest "range 50 600 1" 317 317
check "rounds to the step"     nearest "range 50 600 50" 310 300
check "never above the maximum when rounding" nearest "range 50 620 50" 620 600
check "nearest in a list"      nearest "list 150 200 300 600" 500 600
check "a tie goes down"        nearest "list 150 200 300 600" 250 200
check "unknown: as asked"      nearest "" 300 300

echo "Remembering:"
FILE="$XDG_STATE_HOME/snaphatch/capabilities"
save_capabilities "fujitsu:ScanSnap S1500:1" "$S1500"
check "device"     grep -qx 'DEVICE=fujitsu:ScanSnap S1500:1' "$FILE"
check "resolution" grep -qx 'RESOLUTION=range 50 600 1' "$FILE"
check "only options that can be set" grep -qx 'OPTIONS=source resolution page-width swdeskew swcrop' "$FILE"
save_capabilities "other" "scanimage: open of device failed"
check "a failed read keeps the last result" grep -qx 'RESOLUTION=range 50 600 1' "$FILE"

echo
echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
