# snaphatch-image.sh - work on the scanned page images (part of snaphatch)
#
# Sourced by snaphatch-scan.

# Pixels darker than this (% of white) count as ink. Bleed-through from the
# other side of the sheet is light gray and stays above it.
INK_LEVEL=50
# A page with less ink than this (% of the page) is blank
BLANK_THRESHOLD="${BLANK_THRESHOLD:-0.02}"
# A pixel with more chroma than this (%) counts as colored ...
CHROMA_LEVEL=15
# ... and a page with more colored pixels than this (% of the page) is color
COLOR_THRESHOLD=0.5
# Border (% per side) ignored by blank and color detection: scanner edge shadows
SHAVE=3
# Tesseract's orientation confidence below which a page is not turned
ANGLE_CONFIDENCE=2

# Percentage of the page covered by ink
ink_percent() {
    magick "$1" -colorspace Gray -shave "${SHAVE}%x${SHAVE}%" \
        -threshold "${INK_LEVEL}%" -negate -format "%[fx:mean*100]" info:
}

is_blank() {
    local ink
    ink=$(ink_percent "$1") || return 1
    awk -v ink="$ink" -v max="$BLANK_THRESHOLD" 'BEGIN { exit !(ink < max) }'
}

# Chroma, not HSL saturation: near-white pixels with a faint paper tint have a
# high HSL saturation, which made every page look like color
is_color() {
    local colored
    colored=$(magick "$1" -shave "${SHAVE}%x${SHAVE}%" -colorspace HCL \
        -channel G -separate +channel -threshold "${CHROMA_LEVEL}%" \
        -format "%[fx:mean*100]" info:) || return 1
    awk -v c="$colored" -v min="$COLOR_THRESHOLD" 'BEGIN { exit !(c > min) }'
}

# edit_page IMAGE OPTION... - change a page image. The page is replaced in one
# step: when the scan is stopped halfway, it is still whole.
edit_page() {
    local image=$1; shift
    magick "$image" "$@" "tiff:$image.new" && mv -f "$image.new" "$image"
}

# apply_color IMAGE MODE - auto keeps color only on pages that have any
apply_color() {
    case $2 in
        color) ;;
        gray) edit_page "$1" -colorspace Gray ;;
        bw) edit_page "$1" -colorspace Gray -threshold 60% -type bilevel ;;
        auto) is_color "$1" || edit_page "$1" -colorspace Gray ;;
    esac
}

# sheet_of PAGE SIDES - the sheet that scanned page number PAGE is on. By the
# scanner's numbering, so removing a blank back never shifts later sheets.
sheet_of() {
    if [ "$2" = front ]; then echo "$1"; else echo $((($1 + 1) / 2)); fi
}

# partner_angle ANGLE - how the other side of a sheet must be turned: seen from
# the back, a quarter turn goes the other way
partner_angle() {
    echo $(((360 - $1) % 360))
}

# detect_angle IMAGE - the clockwise turn that puts its text upright; nothing
# when Tesseract can't tell or isn't sure
detect_angle() {
    tesseract "$1" - --psm 0 2>/dev/null | awk -v min="$ANGLE_CONFIDENCE" '
        /^Rotate:/ { angle = $2 }
        /^Orientation confidence:/ { sure = ($3 >= min) }
        END { if (sure) print angle }'
}

# resolve_angles FRONT BACK - the turn for both sides of a sheet; one that is
# not known (empty) follows the other
resolve_angles() {
    local front=$1 back=$2
    if [ -z "$front" ] && [ -z "$back" ]; then
        front=0 back=0
    elif [ -z "$front" ]; then
        front=$(partner_angle "$back")
    elif [ -z "$back" ]; then
        back=$(partner_angle "$front")
    fi
    echo "$front $back"
}

turn_page() {
    [ "$2" = 0 ] || edit_page "$1" -rotate "$2" +repage
}
