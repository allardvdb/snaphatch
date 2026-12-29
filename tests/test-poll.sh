#!/bin/bash
# test-poll.sh - Tests for the scan button: counting presses and choosing a
# profile (../snaphatch-poll). Sourcing it only defines its functions.
# Run: just test   (or: bash tests/test-poll.sh)

set -u
TEST_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
source "$TEST_DIR/fakes.sh"
export XDG_CONFIG_HOME="$WORK/config" XDG_STATE_HOME="$WORK/state"
unset SNAPHATCH_CONFIG BUTTON_SINGLE BUTTON_DOUBLE BUTTON_TRIPLE SCANNER_DEVICE
source "$TEST_DIR/../snaphatch-poll"
CONF="$XDG_CONFIG_HOME/snaphatch/snaphatch.conf"

# The button: STATES lists what the next checks read, 50 ms apart; then "no".
# Checks run in subshells, so the position is kept in a file.
states() { printf '%s\n' "$@" > "$WORK/states"; }
get_button_state() {
    local state
    sleep 0.05
    state=$(head -1 "$WORK/states")
    sed -i 1d "$WORK/states"
    echo "${state:-no}"
}
# presses WANT STATE... - the first press was seen; these follow
presses() { local want=$1; shift; states "$@"; same "$(count_presses)" "$want"; }
settings() { printf '%s\n' "$@" > "$CONF"; }

profile docs FORMAT=pdf
profile pics FORMAT=jpg

echo "Counting presses:"
settings BUTTON_SINGLE=docs BUTTON_DOUBLE=pics
check "one"                       presses 1 no no
check "two"                       presses 2 no yes no
check "two, right after another"  presses 2 yes no
check "three"                     presses 3 no yes no no yes
check "more count as three"       presses 3 yes yes yes yes
check "slow taps still belong together" presses 3 no no no no no no yes no no no no no no yes
check "a failed check is not a press" presses 1 error error
settings BUTTON_SINGLE=docs
states yes yes
START=$EPOCHREALTIME
check "only one when double and triple are unused" same "$(count_presses)" 1
check "and no waiting"            [ $((${EPOCHREALTIME/./} - ${START/./})) -lt 200000 ]

echo "Choosing the profile:"
settings BUTTON_SINGLE=docs BUTTON_DOUBLE=pics
check "single"                    same "$(gesture_profile 1 2>/dev/null)" docs
check "double"                    same "$(gesture_profile 2 2>/dev/null)" pics
check "triple unset: as single"   same "$(gesture_profile 3 2>/dev/null)" docs
settings BUTTON_SINGLE=pics BUTTON_DOUBLE=gone
check "changed settings apply at once" same "$(gesture_profile 1 2>/dev/null)" pics
check "a deleted profile: as single"   same "$(gesture_profile 2 2>/dev/null)" pics
check "and says so"               grep -q "gone" <(gesture_profile 2 2>&1 >/dev/null)
settings BUTTON_SINGLE=gone
check "single deleted: no profile" same "$(gesture_profile 1 2>/dev/null)" ""
settings
check "nothing set: no profile"   same "$(gesture_profile 1 2>/dev/null)" ""

settings BUTTON_SINGLE=:app BUTTON_DOUBLE=:nothing
check "a press can open the app"  same "$(gesture_profile 1)" :app
check "or do nothing"             same "$(gesture_profile 2)" :nothing
check "unset: as single"          same "$(gesture_profile 3)" :app

echo "Opening the app:"
printf '#!/bin/bash\necho "$*" >> "%s/started"\n' "$WORK" > "$WORK/bin/systemd-run"
chmod +x "$WORK/bin/systemd-run"
printf '' > "$WORK/poll-notify"
PATH="$WORK/bin:/usr/bin" HOME="$WORK/nobody" APP_COMMAND=no-such-app RUN=poll open_app
check "not installed: says so"    grep -q 'not installed' "$WORK/poll-notify"
check "and starts nothing"        not test -e "$WORK/started"
printf '#!/bin/bash\n' > "$WORK/bin/snaphatch-app"; chmod +x "$WORK/bin/snaphatch-app"
PATH="$WORK/bin:$PATH" RUN=poll open_app
check "starts it outside the button service" grep -qE -- "--user .*bin/snaphatch-app$" "$WORK/started"

echo "Presses during a scan:"
states no yes no yes no no no
drain_presses
check "are dropped"               same "$(get_button_state)" no

echo "A scanner that stops answering:"
USB_DEVICES="$WORK/usb"
mkdir -p "$USB_DEVICES/3-1" "$USB_DEVICES/3-2"
echo "Some mouse" > "$USB_DEVICES/3-1/product"
printf 'ScanSnap S1500\n' > "$USB_DEVICES/3-2/product"
echo 04c5 > "$USB_DEVICES/3-2/idVendor"; echo 3 > "$USB_DEVICES/3-2/busnum"; echo 41 > "$USB_DEVICES/3-2/devnum"
printf '#!/bin/bash\necho "$*" >> "%s/resets"\n' "$WORK" > "$WORK/bin/usbreset"
cat > "$WORK/bin/stuck" <<'EOF'
#!/bin/bash
[ -n "${SANE_DEBUG_FUJITSU:-}" ] && echo "[fujitsu] WARNING: Brain-dead scanner. Hitting with stick" >&2
echo "scanimage: open of device failed: Invalid argument" >&2; exit 1
EOF
cat > "$WORK/bin/busy" <<'EOF'
#!/bin/bash
echo "[sanei_usb] sanei_usb_open: libusb complained: Resource busy" >&2; exit 1
EOF
chmod +x "$WORK"/bin/{usbreset,stuck,busy}
# fails SCANIMAGE N - that many failed checks in a row, with this scanimage
fails() {
    cp "$WORK/bin/$1" "$WORK/bin/scanimage"
    printf '' > "$WORK/resets"; printf '' > "$WORK/poll-notify"
    scanner_answers
    for _ in $(seq "$2"); do PATH="$WORK/bin:$PATH" RUN=poll scanner_failed >/dev/null; done
}
DEVICE=fake
fails stuck 1
check "a stuck scanner is reset at once"         same "$(cat "$WORK/resets")" "003/041"
check "without bothering anyone yet"             same "$(cat "$WORK/poll-notify")" ""
printf '' > "$WORK/resets"
scanner_answers; cp "$WORK/bin/busy" "$WORK/bin/scanimage"; PATH="$WORK/bin:$PATH" scanner_failed >/dev/null
cp "$WORK/bin/stuck" "$WORK/bin/scanimage"; PATH="$WORK/bin:$PATH" scanner_failed >/dev/null
check "also when only the second check shows it" same "$(cat "$WORK/resets")" "003/041"
fails stuck 9
check "but not over and over"                    same "$(wc -l < "$WORK/resets")" 1
fails stuck 12
check "it says so, once, if that doesn't help"   same "$(grep -c 'not responding' "$WORK/poll-notify")" 1
fails busy 12
check "one in use by another program is left alone" same "$(cat "$WORK/resets" "$WORK/poll-notify")" ""
settings NOTIFICATIONS=none
fails stuck 12
check "no notification when they are off"        same "$(cat "$WORK/poll-notify")" ""

# The whole script with a scanner that sees two taps, and a stub scan
echo "Button to scan:"
cp "$TEST_DIR"/../snaphatch-{poll,config.sh,caps.sh} "$WORK/"
cat > "$WORK/snaphatch-scan" <<EOF
#!/bin/bash
echo "\$SNAPHATCH_SOURCE \$*" >> "$WORK/scans"
EOF
chmod +x "$WORK/snaphatch-scan"
cat > "$WORK/bin/scanimage" <<EOF
#!/bin/bash
echo x >> "$WORK/checks"
state=no
# Settling at the start takes a while; then two taps
case \$(wc -l < "$WORK/checks") in 8 | 11) state=yes ;; esac
echo '    --resolution 50..600dpi (in steps of 1) [600]'
echo "    --scan[=(yes|no)] [\$state] [hardware]"
EOF
settings SCANNER_DEVICE=fake BUTTON_SINGLE=docs BUTTON_DOUBLE=pics
PATH="$WORK/bin:$PATH" bash "$WORK/snaphatch-poll" > "$WORK/poll-out" 2>&1 &
POLL=$!
wait_for "$WORK/scans" .
check "two taps scan once, with the double-press profile" same "$(cat "$WORK/scans")" "button --profile pics"
check "remembers what the scanner can do" grep -qx 'RESOLUTION=range 50 600 1' "$WORK/state/snaphatch/capabilities"
kill "$POLL"; wait "$POLL"
check "stopping exits 143" same "$?" 143

echo "Button to nothing:"
rm -f "$WORK/scans" "$WORK/checks"
settings SCANNER_DEVICE=fake BUTTON_SINGLE=docs BUTTON_DOUBLE=:nothing
PATH="$WORK/bin:$PATH" bash "$WORK/snaphatch-poll" > "$WORK/poll-out" 2>&1 &
POLL=$!
wait_for "$WORK/poll-out" 'does nothing'
kill "$POLL"; wait "$POLL"
check "says so, and doesn't scan" not test -e "$WORK/scans"

# The whole script, with a scanimage that never lists a ScanSnap
echo "No supported scanner:"
cat > "$WORK/bin/scanimage" <<EOF
#!/bin/sh
echo x >> "$WORK/tries"
echo "device \\\`v4l:/dev/video0' is a Noname webcam"
EOF
printf '#!/bin/sh\n' > "$WORK/bin/sleep"
chmod +x "$WORK/bin/sleep"
settings
PATH="$WORK/bin:$PATH" timeout 20 bash "$TEST_DIR/../snaphatch-poll" > "$WORK/none-out" 2>&1
check "exits 0"                    same "$?" 0
check "retries detection 15 times" same "$(wc -l < "$WORK/tries")" 15
check "says why it stops"          grep -q 'not supported' "$WORK/none-out"

finish
