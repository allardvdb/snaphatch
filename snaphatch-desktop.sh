# snaphatch-desktop.sh - notifications and opening files (part of snaphatch)
#
# Sourced by snaphatch-scan.
#
# Progress updates one popup in place by reusing the ID the server assigned.
# Not a hardcoded -r ID: servers should replace an existing notification "with
# no flicker or other visual cues", and KDE Plasma does this strictly, so an ID
# without a live popup lands silently in the history panel.
#
# No -u low: GNOME Shell never banners low-urgency notifications and keeps a
# replaced notification's old urgency, so the final one would go unseen.

NOTIFY_ID=""

# Servers render a small subset of HTML in the body
escape_markup() {
    sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g'
}

# notify_progress TITLE BODY - -t 0 keeps the popup up during long stages;
# after the ~5s default, updates would land silently in the history panel
notify_progress() {
    [ "${NOTIFICATIONS:-all}" = all ] || return 0
    if [ -z "$NOTIFY_ID" ]; then
        NOTIFY_ID=$(notify-send --print-id -t 0 -i scanner "$1" "$2" 2>/dev/null) || NOTIFY_ID=""
    else
        notify-send -r "$NOTIFY_ID" -t 0 -i scanner "$1" "$2" 2>/dev/null || true
    fi
}

# file_uri PATH - every byte outside the unreserved set is escaped
file_uri() {
    local LC_ALL=C path=$1 out="" c i
    for ((i = 0; i < ${#path}; i++)); do
        c=${path:i:1}
        case $c in
            [a-zA-Z0-9/._~-]) out+=$c ;;
            *) printf -v c '%%%02X' "'$c"; out+=%${c: -2} ;;
        esac
    done
    echo "file://$out"
}

# show_in_folder PATH... - select the files in the file manager, or just open
# their folder where no file manager offers that
show_in_folder() {
    local uris=() path
    for path in "$@"; do uris+=("$(file_uri "$path")"); done
    busctl --user call org.freedesktop.FileManager1 /org/freedesktop/FileManager1 \
        org.freedesktop.FileManager1 ShowItems ass "${#uris[@]}" "${uris[@]}" "" >/dev/null 2>&1 \
        || xdg-open "$(dirname "$1")"
}

# final_notification TITLE BODY [ACTION...] - replace the progress popup.
# ACTIONS: open, folder (act on HISTORY_FILES), removed (REMOVED_DIR), log,
# paperless. A failure (title "Scan Failed") stays up until dismissed. With
# actions notify-send waits for a click, so that happens in the background,
# without the scan lock (descriptor 9).
final_notification() {
    local title=$1 body args=() action
    case ${NOTIFICATIONS:-all} in
        none) return 0 ;;
        errors) [ "$title" = "Scan Failed" ] || return 0 ;;
    esac
    body=$(printf '%s' "$2" | escape_markup); shift 2
    [ -n "$NOTIFY_ID" ] && args+=(-r "$NOTIFY_ID")
    if [ "$title" = "Scan Failed" ]; then
        args+=(-u critical -i dialog-error)
    else
        args+=(-i scanner)
    fi
    for action in "$@"; do
        case $action in
            open) args+=("--action=open=Open") ;;
            folder) args+=("--action=folder=Show in folder") ;;
            removed) args+=("--action=removed=Show blank pages") ;;
            log) args+=("--action=log=View log") ;;
            paperless) args+=("--action=paperless=Open Paperless") ;;
        esac
    done
    if [ $# -eq 0 ]; then
        notify-send "${args[@]}" "$title" "$body" 2>/dev/null || true
        return 0
    fi
    (
        # The scan ignores signals while it ends; this must not, or stopping the
        # button service waits for someone to answer the popup
        trap - EXIT TERM INT HUP
        case $(notify-send "${args[@]}" "$title" "$body" 2>/dev/null) in
            open) xdg-open "${HISTORY_FILES[0]}" ;;
            folder) show_in_folder "${HISTORY_FILES[@]}" ;;
            removed) xdg-open "$REMOVED_DIR" ;;
            log) xdg-open "$HISTORY_DIR/log" ;;
            paperless) xdg-open "$PAPERLESS_URL" ;;
        esac
    ) >/dev/null 2>&1 9>&- &
}
