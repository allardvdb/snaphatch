# snaphatch-history.sh - record every scan attempt (part of snaphatch)
#
# Sourced by snaphatch-scan. Each attempt gets a folder in
# ~/.local/state/snaphatch/history/ with its log and a "record" of KEY=value
# lines: START END (epoch seconds) SOURCE (button, app, command) PROFILE
# PROFILE_NAME NAME STATUS (running, done, failed) STAGE SIDES BLANKS DELIVERY
# ERROR NOTE PID, and a FILE line per resulting file. A record that says
# running while its PID is gone was interrupted.

declare -A HISTORY_VALUES=()
HISTORY_FILES=()
HISTORY_DIR=""

snaphatch_state_dir() {
    echo "${XDG_STATE_HOME:-$HOME/.local/state}/snaphatch"
}

# history_start - make this attempt's folder; SNAPHATCH_ATTEMPT names it, so
# whoever starts a scan can follow it
history_start() {
    HISTORY_DIR=${SNAPHATCH_ATTEMPT:-$(snaphatch_state_dir)/history/$(date '+%Y%m%d-%H%M%S')-$RANDOM}
    mkdir -p "$HISTORY_DIR"
    : > "$HISTORY_DIR/log"
    history_set START "$(date +%s)" STATUS running PID "$$" SOURCE "${SNAPHATCH_SOURCE:-command}"
}

# history_set KEY VALUE [KEY VALUE...]
history_set() {
    while [ $# -ge 2 ]; do
        HISTORY_VALUES[$1]=${2//$'\n'/ }
        shift 2
    done
    history_write
}

history_add_file() {
    HISTORY_FILES+=("${1//$'\n'/ }")
    history_write
}

# Replaced in one step, so a reader never sees half a record
history_write() {
    local key file
    [ -n "$HISTORY_DIR" ] || return 0
    {
        for key in "${!HISTORY_VALUES[@]}"; do
            printf '%s=%s\n' "$key" "${HISTORY_VALUES[$key]}"
        done | sort
        for file in "${HISTORY_FILES[@]}"; do
            printf 'FILE=%s\n' "$file"
        done
    } > "$HISTORY_DIR/record.new" && mv "$HISTORY_DIR/record.new" "$HISTORY_DIR/record"
}
