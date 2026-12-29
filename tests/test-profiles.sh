#!/bin/bash
# test-profiles.sh - Tests for reading and checking profiles (snaphatch-config.sh)
# Run: just test   (or: bash tests/test-profiles.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
export XDG_CONFIG_HOME="$WORK/config" XDG_STATE_HOME="$WORK/state"
unset SNAPHATCH_CONFIG JPEG_QUALITY OCR_LANGS
DIR="$XDG_CONFIG_HOME/snaphatch/profiles"
mkdir -p "$DIR"
LIB="$TEST_DIR/../snaphatch-config.sh"

PASS=0
FAIL=0
check() {
    local name=$1; shift
    if "$@"; then echo "  ok   $name"; PASS=$((PASS + 1)); else echo "  FAIL $name"; FAIL=$((FAIL + 1)); fi
}
# value ID KEY [VAR=value...] - SNAPHATCH_KEY after loading the settings and profile ID
value() {
    local id=$1 key=$2; shift 2
    env "$@" bash -c 'source "$1"; load_config; load_profile "$2" >/dev/null || exit 1; v="SNAPHATCH_$3"; printf %s "${!v-UNSET}"' _ "$LIB" "$id" "$key"
}
# is WANT ID KEY [VAR=value...]
is() { local want=$1; shift; [ "$(value "$@")" = "$want" ]; }
# rejected LINE - a profile with this line fails validation, naming the key
rejected() {
    local out
    printf '%s\n' "$1" > "$DIR/bad.conf"
    out=$(bash -c 'source "$1"; load_profile bad && validate_profile' _ "$LIB") && return 1
    [[ "$out" == "Error: profile: ${1%%=*} "* ]]
}
accepted() {
    printf '%s\n' "$@" > "$DIR/good.conf"
    bash -c 'source "$1"; load_profile good && validate_profile' _ "$LIB" >/dev/null
}
load_fails() { ! bash -c 'source "$1"; load_profile "$2"' _ "$LIB" "$1" > "$WORK/err" && grep -q '^Error: ' "$WORK/err"; }

cat > "$DIR/odd.conf" <<'EOF'
# a comment
NAME=Bills & "taxes" = é
OUTPUT_DIR="/tmp/my scans/a=b"
FORMAT=jpg
JPEG_QUALITY=70
UNKNOWN=1
EOF
echo 'JPEG_QUALITY=50' > "$XDG_CONFIG_HOME/snaphatch/snaphatch.conf"

echo "Reading:"
check "keeps spaces, &, =, quotes, accents" is 'Bills & "taxes" = é' odd NAME
check "strips one pair of quotes"           is '/tmp/my scans/a=b' odd OUTPUT_DIR
check "same names in the environment don't leak" is jpg odd FORMAT FORMAT=png NAME=evil
check "SNAPHATCH_ environment wins"         is png odd FORMAT SNAPHATCH_FORMAT=png
check "profile wins over snaphatch.conf"    is 70 odd JPEG_QUALITY
check "environment wins over the profile"   is 20 odd JPEG_QUALITY JPEG_QUALITY=20
check "unknown keys are ignored"            is UNSET odd UNKNOWN

echo "Ids:"
check "outside the folder is refused" load_fails ../odd
check "spaces and capitals are refused" load_fails 'A b'
check "empty is refused"   load_fails ''
check "missing is refused" load_fails nothere

echo "Checking values:"
for key in FORMAT SPLIT IMAGE_SPLIT DELIVERY SIDES COLOR OCR SKIP_BLANK STRAIGHTEN CROP ROTATE JPEG_QUALITY RESOLUTION; do
    check "$key=foo is refused" rejected "$key=foo"
done
check "JPEG_QUALITY=0 is refused"    rejected JPEG_QUALITY=0
check "JPEG_QUALITY=101 is refused"  rejected JPEG_QUALITY=101
check "IMAGE_SPLIT=batch is refused" rejected IMAGE_SPLIT=batch
check "a bad language is refused"    rejected 'OCR_LANGS=eng -x'
check "relative folder is refused"   rejected OUTPUT_DIR=scans
check "an empty profile is fine"     accepted ''
check "a full profile is fine" accepted FORMAT=jpg SPLIT=sheet IMAGE_SPLIT=side DELIVERY=folder \
    OUTPUT_DIR=/tmp/x 'FILENAME={profile} {date}' SIDES=front RESOLUTION=600 JPEG_QUALITY=100 COLOR=bw \
    OCR=false OCR_LANGS=eng+nld SKIP_BLANK=false STRAIGHTEN=true CROP=card ROTATE=270

echo "Listing:"
rm -f "$DIR/bad.conf" "$DIR/good.conf"
echo 'FORMAT=pdf' > "$DIR/plain.conf"
check "lists id and name, id when unnamed" [ "$(bash "$TEST_DIR/../snaphatch" profiles)" = $'odd\tBills & "taxes" = é\nplain\tplain' ]

echo
echo "$PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
