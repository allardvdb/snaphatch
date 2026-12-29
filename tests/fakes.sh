# fakes.sh - a fake scanner and desktop for the tests; sourced after WORK is set
#
# Puts fake commands in $WORK/bin and defines run_scan. Pages are small so the
# tests are quick. FAKE_PAGES lists what the scanner feeds: r, g, b, y are
# pages with a block of that color, w is a blank one.

mkdir -p "$WORK/bin" "$WORK/home" "$WORK/pages"
for spec in r:red g:lime b:blue y:yellow; do
    magick -size 220x307 xc:white -fill "${spec#*:}" -draw 'rectangle 60,60 160,200' \
        -fill black -draw 'rectangle 60,220 160,230' "$WORK/pages/${spec%%:*}.tiff" &
done
magick -size 220x307 xc:white "$WORK/pages/w.tiff"
wait

cat > "$WORK/bin/scanimage" <<EOF
#!/bin/bash
if [[ " \$* " == *" -A "* ]]; then
    echo '    --resolution 50..600dpi (in steps of 1) [600]'
    echo '    --swcrop[=(yes|no)] [no] [advanced]'
    echo '    --swdeskew[=(yes|no)] [no] [advanced]'
    exit 0
fi
printf '%s\n' "\$@" > "$WORK/\$RUN-scanimage-args"
for a in "\$@"; do case \$a in --batch=*) pat=\${a#--batch=};; esac; done
n=0
for page in \${FAKE_PAGES-r}; do
    n=\$((n + 1))
    cp "$WORK/pages/\$page.tiff" "\$(printf "\$pat" \$n)"
done
[ -n "\${FAKE_SCAN_HANG:-}" ] && { touch "$WORK/\$RUN-hanging"; sleep "\$FAKE_SCAN_HANG"; }
[ \$n -eq 0 ] && exit 7
exit "\${FAKE_SCAN_EXIT:-0}"
EOF
# Answers 200, or 500 for the uploads whose number is in FAKE_BAD_UPLOADS
cat > "$WORK/bin/curl" <<EOF
#!/bin/bash
printf '%s\n' "\$@" >> "$WORK/\$RUN-curl-args"
[[ " \$* " == *" @- "* ]] && cat >> "$WORK/\$RUN-curl-headers"
n=\$(grep -c '^document=' "$WORK/\$RUN-curl-args")
code=200
[[ " \${FAKE_BAD_UPLOADS:-} " == *" \$n "* ]] && code=500
printf '"task"\n%s' "\$code"
EOF
# FAKE_CLICK_WAIT: a notification with buttons waits this long for a click;
# FAKE_CLICK: the button that is clicked then
cat > "$WORK/bin/notify-send" <<EOF
#!/bin/bash
(IFS='|'; echo "\$*") >> "$WORK/\$RUN-notify"
for a in "\$@"; do
    [ "\$a" = --print-id ] && echo 7
    if [[ "\$a" == --action=* ]]; then buttons=1; fi
done
if [ -n "\${buttons:-}" ]; then sleep "\${FAKE_CLICK_WAIT:-0}"; echo "\${FAKE_CLICK:-}"; fi
exit 0
EOF
cat > "$WORK/bin/systemctl" <<EOF
#!/bin/bash
echo "\$*" >> "$WORK/\$RUN-systemctl"
[ "\$2" = is-active ] && exit "\${FAKE_SERVICE_ACTIVE:-3}"
exit 0
EOF
cat > "$WORK/bin/ocrmypdf" <<EOF
#!/bin/bash
printf '%s\n' "\$@" > "$WORK/\$RUN-ocrmypdf-args"
head -c 8 "\$1" > "$WORK/\$RUN-ocr-input"
exec magick "\$1" "\$2"
EOF
# Orientation: FAKE_ANGLE, or not detected. Text: the number of pages
cat > "$WORK/bin/tesseract" <<'EOF'
#!/bin/bash
if [[ " $* " == *" --psm 0 "* ]]; then
    [ -n "${FAKE_ANGLE:-}" ] || { echo "Too few characters" >&2; exit 1; }
    printf 'Rotate: %s\nOrientation confidence: 9.1\n' "$FAKE_ANGLE"
    exit 0
fi
echo "text of $(magick identify "$1" | wc -l) page(s)"
EOF
for cmd in busctl xdg-open; do
    printf '#!/bin/bash\nprintf "%%s\\n" "%s" "$@" >> "%s/$RUN-opened"\n' "$cmd" "$WORK" > "$WORK/bin/$cmd"
done
printf '#!/bin/sh\necho "%s"\n' "$WORK/home/My Docs" > "$WORK/bin/xdg-user-dir"
chmod +x "$WORK"/bin/*
for cmd in scanimage systemctl notify-send curl; do
    if [ "$(PATH="$WORK/bin:$PATH" command -v $cmd)" != "$WORK/bin/$cmd" ]; then
        echo "fake $cmd is not first on PATH, not running"; exit 1
    fi
done

OUT="$WORK/home/My Docs/snaphatch"
HISTORY="$WORK/state/snaphatch/history"
PROFILES="$WORK/config/snaphatch/profiles"
mkdir -p "$PROFILES"

# scan_env RUN [VAR=value...] -- ARGS... - snaphatch-scan with only the fakes
# and an empty home; its attempt folder is $HISTORY/RUN
scan_env() {
    local run=$1 vars=(); shift
    while [ "$1" != -- ]; do vars+=("$1"); shift; done
    shift
    exec env -i LANG=C.UTF-8 RUN="$run" HOME="$WORK/home" PATH="$WORK/bin:$PATH" \
        XDG_CONFIG_HOME="$WORK/config" XDG_STATE_HOME="$WORK/state" XDG_CACHE_HOME="$WORK/cache" \
        SCANNER_DEVICE=fake SNAPHATCH_ATTEMPT="$HISTORY/$run" "${vars[@]}" \
        bash "$TEST_DIR/../snaphatch-scan" "$@"
}
run_scan() { (scan_env "$@") > "$WORK/$1-out" 2>&1; }
# profile ID LINE... - write a profile
profile() { local id=$1; shift; printf '%s\n' "$@" > "$PROFILES/$id.conf"; }
# record RUN KEY - values of KEY in a run's history record
record() { sed -n "s/^$2=//p" "$HISTORY/$1/record"; }
wait_for() {
    for _ in $(seq 50); do
        grep -q -- "$2" "$1" 2>/dev/null && return 0
        sleep 0.1
    done
    return 1
}

PASS=0
FAIL=0
check() {
    local name=$1; shift
    if "$@"; then echo "  ok   $name"; PASS=$((PASS + 1)); else echo "  FAIL $name"; FAIL=$((FAIL + 1)); fi
}
same() { [ "$1" = "$2" ] || { echo "       got: '$1' instead of: '$2'"; return 1; }; }
not() { ! "$@"; }
finish() { echo; echo "$PASS passed, $FAIL failed"; [ "$FAIL" -eq 0 ]; }
