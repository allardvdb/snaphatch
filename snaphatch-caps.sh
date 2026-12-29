# snaphatch-caps.sh - what the connected scanner can do (part of snaphatch)
#
# Sourced by snaphatch-scan and snaphatch-poll. Everything here works on the
# text of `scanimage -A`; only one program at a time can open the scanner, so
# whoever holds it saves the result for the others.

# parse_resolutions - from `scanimage -A` on stdin, print "range MIN MAX STEP"
# or "list V V ..."; nothing (and status 1) if there is no resolution option.
# Examples: --resolution 50..600dpi (in steps of 1) [600]
#           --resolution 150|200|300|600dpi [300]
parse_resolutions() {
    local line
    line=$(grep -m1 -E '^ *--resolution ')
    if [[ "$line" =~ --resolution\ ([0-9]+)(\.[0-9]+)?\.\.([0-9]+) ]]; then
        local min=${BASH_REMATCH[1]} max=${BASH_REMATCH[3]} step=1
        [[ "$line" =~ in\ steps\ of\ ([0-9]+) ]] && [ "${BASH_REMATCH[1]}" -gt 0 ] && step=${BASH_REMATCH[1]}
        echo "range $min $max $step"
    elif [[ "$line" =~ --resolution\ (auto\|)?([0-9|]+) ]]; then
        echo "list ${BASH_REMATCH[2]//|/ }"
    else
        return 1
    fi
}

# nearest_resolution SPEC WANT - the supported dpi closest to WANT; WANT itself
# when SPEC (from parse_resolutions) is empty
nearest_resolution() {
    local want=$2 best="" v
    # shellcheck disable=SC2086 # SPEC is a list of words
    set -- $1
    case "${1:-}" in
        range)
            local min=$2 max=$3 step=$4
            [ "$want" -lt "$min" ] && want=$min
            [ "$want" -gt "$max" ] && want=$max
            best=$((min + (want - min + step / 2) / step * step))
            [ "$best" -gt "$max" ] && best=$((best - step))
            ;;
        list)
            shift
            for v in "$@"; do
                if [ -z "$best" ] || [ $(((v - want) * (v - want))) -lt $(((best - want) * (best - want))) ]; then
                    best=$v
                fi
            done
            ;;
    esac
    echo "${best:-$want}"
}

# settable_options - names of the options that can be set, from `scanimage -A`
# on stdin. Different models have different ones: --overscan and --prepick
# exist on the iX500 but not the S1500.
settable_options() {
    grep -E '^ +--?[a-z]' | grep -vE '\[(inactive|read-only|hardware)\]' \
        | sed -E 's/^ +--?([a-z0-9-]+).*/\1/'
}

capabilities_file() {
    echo "${XDG_STATE_HOME:-$HOME/.local/state}/snaphatch/capabilities"
}

# save_capabilities DEVICE TEXT - remember what `scanimage -A` said, so
# profiles can be edited while the scanner is busy or unplugged. A failed read
# has no resolution and leaves the last result alone.
save_capabilities() {
    local device=$1 text=$2 file resolution
    resolution=$(printf '%s\n' "$text" | parse_resolutions) || return 0
    file=$(capabilities_file)
    mkdir -p "$(dirname "$file")"
    {
        echo "DEVICE=$device"
        echo "RESOLUTION=$resolution"
        echo "OPTIONS=$(printf '%s\n' "$text" | settable_options | paste -sd ' ')"
    } > "$file.$$" && mv "$file.$$" "$file"
}
