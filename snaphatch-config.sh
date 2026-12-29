# snaphatch-config.sh - read the snaphatch config file and profiles (part of snaphatch)
#
# Sourced by snaphatch-scan, snaphatch-poll and snaphatch. The files hold plain
# KEY=value lines. They are parsed here, never sourced, so they can't run code.

# Settings snaphatch reads from the config file
SNAPHATCH_KEYS="SCANNER_DEVICE COLOR_DETECT PAPERLESS_URL PAPERLESS_TOKEN PAPERLESS_CA PAPERLESS_CONSUME_DIR BLANK_THRESHOLD JPEG_QUALITY OCR_LANGS NOTIFICATIONS BUTTON_SINGLE BUTTON_DOUBLE BUTTON_TRIPLE"
# Settings a profile can hold; each is read into SNAPHATCH_<key>
PROFILE_KEYS="NAME FORMAT SPLIT IMAGE_SPLIT DELIVERY OUTPUT_DIR FILENAME SIDES RESOLUTION JPEG_QUALITY COLOR OCR OCR_LANGS SKIP_BLANK STRAIGHTEN CROP ROTATE"
# Keys whose value came from a config file rather than the environment
KEYS_FROM_FILE=" "

# read_settings FILE KEYS PREFIX - export the listed settings from FILE as
# PREFIX<key>, unless already set in the environment. Blank lines, comments,
# unknown keys and malformed lines are skipped; one pair of surrounding quotes
# is stripped.
read_settings() {
    local file=$1 keys=$2 prefix=$3 line key val
    [ -f "$file" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        [[ "$line" =~ ^([A-Z_]+)=(.*)$ ]] || continue
        key=${BASH_REMATCH[1]}
        val=${BASH_REMATCH[2]}
        [[ " $keys " == *" $key "* ]] || continue
        key=$prefix$key
        [ -z "${!key+set}" ] || continue
        case "$val" in
            \"*\" | \'*\') [ "${#val}" -ge 2 ] && val=${val:1:-1} ;;
        esac
        KEYS_FROM_FILE+="$key "
        export "$key=$val"
    done < "$file"
    return 0
}

# load_config [FILE] - export the known settings from FILE (default: the
# snaphatch config) that are not already set in the environment, so a value
# given on the command line wins.
load_config() {
    read_settings "${1:-${SNAPHATCH_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/snaphatch/snaphatch.conf}}" \
        "$SNAPHATCH_KEYS" ""
}

profiles_dir() {
    echo "${XDG_CONFIG_HOME:-$HOME/.config}/snaphatch/profiles"
}

# valid_profile_id ID - ids are file names, so nothing but a-z, 0-9 and -
valid_profile_id() {
    [[ "$1" =~ ^[a-z0-9][a-z0-9-]*$ ]]
}

# load_profile ID - read profile ID into SNAPHATCH_<key> variables. The prefix
# keeps a NAME or FORMAT in the user's environment out of the scan;
# SNAPHATCH_FORMAT=png does override the profile.
load_profile() {
    local id=$1 file key prefixed
    if ! valid_profile_id "$id"; then
        echo "Error: not a profile id: '$id'"
        return 1
    fi
    file="$(profiles_dir)/$id.conf"
    if [ ! -r "$file" ]; then
        echo "Error: no such profile: $id"
        return 1
    fi
    # Settings that also exist in snaphatch.conf: the environment wins over
    # the profile, the profile over the file
    for key in JPEG_QUALITY OCR_LANGS; do
        prefixed=SNAPHATCH_$key
        if [ -n "${!key+set}" ] && [[ "$KEYS_FROM_FILE" != *" $key "* ]] && [ -z "${!prefixed+set}" ]; then
            export "$prefixed=${!key}"
        fi
    done
    read_settings "$file" "$PROFILE_KEYS" SNAPHATCH_
    [ -n "${SNAPHATCH_NAME:-}" ] || SNAPHATCH_NAME=$id
}

# validate_profile - check the SNAPHATCH_<key> values that are set, before any
# paper is fed
validate_profile() {
    local rule key var val allowed
    for rule in \
        "FORMAT pdf jpg png tiff text" \
        "SPLIT batch sheet side" \
        "IMAGE_SPLIT side sheet" \
        "DELIVERY folder paperless-api paperless-folder" \
        "SIDES both front" \
        "COLOR auto color gray bw" \
        "OCR true false" \
        "SKIP_BLANK true false" \
        "STRAIGHTEN true false" \
        "CROP auto card a4 letter none" \
        "ROTATE auto 0 90 180 270"
    do
        key=${rule%% *}
        allowed=${rule#* }
        var=SNAPHATCH_$key
        val=${!var:-}
        if [ -n "$val" ] && { [[ "$val" == *" "* ]] || [[ " $allowed " != *" $val "* ]]; }; then
            echo "Error: profile: $key must be one of: $allowed (not '$val')"
            return 1
        fi
    done
    val=${SNAPHATCH_RESOLUTION:-300}
    if ! [[ "$val" =~ ^[1-9][0-9]{1,4}$ ]]; then
        echo "Error: profile: RESOLUTION must be a number of dpi (not '$val')"
        return 1
    fi
    val=${SNAPHATCH_JPEG_QUALITY:-85}
    if ! [[ "$val" =~ ^[1-9][0-9]?$|^100$ ]]; then
        echo "Error: profile: JPEG_QUALITY must be 1 to 100 (not '$val')"
        return 1
    fi
    val=${SNAPHATCH_OCR_LANGS:-eng}
    if ! [[ "$val" =~ ^[A-Za-z0-9_]+(\+[A-Za-z0-9_]+)*$ ]]; then
        echo "Error: profile: OCR_LANGS must be language codes joined by + (not '$val')"
        return 1
    fi
    val=${SNAPHATCH_OUTPUT_DIR:-/}
    if [[ "$val" != /* ]]; then
        echo "Error: profile: OUTPUT_DIR must be a full path (not '$val')"
        return 1
    fi
}

# list_profiles - one "id<TAB>name" line per profile
list_profiles() {
    local file id
    for file in "$(profiles_dir)"/*.conf; do
        id=$(basename "$file" .conf)
        [ -f "$file" ] && valid_profile_id "$id" || continue
        (
            unset SNAPHATCH_NAME
            load_profile "$id" >/dev/null && printf '%s\t%s\n' "$id" "$SNAPHATCH_NAME"
        )
    done
}
