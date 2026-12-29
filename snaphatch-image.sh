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

# Finding a sheet or card: the scanner's background is light, about as light as
# white paper, and the sheet casts a soft shadow on it. What tells it from both
# is that its edges are sharp: they differ from a blurred copy of the page.
EDGE_LEVEL=4      # % difference from the blurred copy that counts as an edge
MAX_TILT=30  # degrees; more than this is not a sheet fed crooked

# edge_mask IMAGE DPI - its sharp edges at 100 dpi, as a PBM in text form
edge_mask() {
    magick "$1" -resize "$(awk -v d="$2" 'BEGIN { print 10000 / d }')%" \
        \( +clone -blur 0x4 \) -compose difference -composite -separate -evaluate-sequence max \
        -shave 3x3 -bordercolor black -border 3x3 -threshold "$EDGE_LEVEL%" \
        -morphology Close Disk:4 -morphology Open Disk:1.5 \
        -define connected-components:area-threshold=400 -define connected-components:mean-color=true \
        -connected-components 8 -threshold 50% -negate -compress none pbm:-
}

# fit_edges - reads a edge_mask; writes "ANGLE X Y WIDTH HEIGHT": the tilt in
# degrees (clockwise), and the middle and size of the sheet in mask pixels.
# Fails when the outline is not that of one straight-sided sheet.
fit_edges() {
    awk -v max_tilt="$MAX_TILT" '
        function median(v, n,    i, j, k, t, lo, hi, p) {
            lo = 1; hi = n; k = int((n + 1) / 2)
            while (lo < hi) {
                p = v[k]; i = lo; j = hi
                do {
                    while (v[i] < p) i++
                    while (p < v[j]) j--
                    if (i <= j) { t = v[i]; v[i] = v[j]; v[j] = t; i++; j-- }
                } while (i <= j)
                if (j < k) lo = i
                if (k < i) hi = j
            }
            return v[k]
        }
        # A line through points from..to of side P: SLOPE, AT (its value in the
        # middle) and FIT (the share of the points on it). The median slope
        # first, so bumps and gaps do not count; then least squares.
        function line(P, from, to,    i, n, half, mid, s, v, k, d, near, sx, sy, sxx, sxy) {
            half = int((to - from) / 2); mid = (from + to) / 2; n = 0
            for (i = from; i + half <= to; i++)
                if (P[i] >= 0 && P[i + half] >= 0) s[++n] = (P[i + half] - P[i]) / half
            FIT = 0; if (n < 8) return
            SLOPE = median(s, n); n = 0
            for (i = from; i <= to; i++) if (P[i] >= 0) v[++n] = P[i] - SLOPE * (i - mid)
            AT = median(v, n)
            for (k = 0; k < 4; k++) {
                near = k ? 1.2 : 2.5; n = sx = sy = sxx = sxy = 0
                for (i = from; i <= to; i++) {
                    d = P[i] - AT - SLOPE * (i - mid)
                    if (P[i] < 0 || d > near || d < -near) continue
                    n++; sx += i - mid; sy += P[i]; sxx += (i - mid) ^ 2; sxy += (i - mid) * P[i]
                }
                if (n < 8) return
                SLOPE = (n * sxy - sx * sy) / (n * sxx - sx * sx); AT = (sy - SLOPE * sx) / n
            }
            FIT = n / (to - from + 1)
        }
        function outermost(P, from, to, slope, way,    i, v, far, found) {
            for (i = from; i <= to; i++) if (P[i] >= 0) {
                v = P[i] - slope * (i - (from + to) / 2)
                if (!found || (v - far) * way > 0) { far = v; found = 1 }
            }
            return far
        }
        function add(x, y) { X[++points] = x; Y[points] = y }
        # The direction of the smallest rectangle around all points, between
        # -45 and 45 degrees: tried in steps of 1 degree, good enough to tell
        # the sides apart
        function rough_tilt(    t, k, a, co, si, u, v, u0, u1, v0, v1, area, best, found) {
            for (t = -45; t < 45; t++) {
                a = t / 57.29578; co = cos(a); si = sin(a); u0 = v0 = 1e9; u1 = v1 = -1e9
                for (k = 1; k <= points; k++) {
                    u = X[k] * co + Y[k] * si; v = Y[k] * co - X[k] * si
                    if (u < u0) u0 = u
                    if (u > u1) u1 = u
                    if (v < v0) v0 = v
                    if (v > v1) v1 = v
                }
                area = (u1 - u0) * (v1 - v0)
                if (!found || area < best) { found = 1; best = area; ROUGH = a }
            }
        }
        NR == 1 { next }
        NR == 2 {
            w = $1; h = $2
            for (x = 0; x < w; x++) T[x] = B[x] = -1
            for (y = 0; y < h; y++) L[y] = R[y] = -1
            next
        }
        {
            for (i = 1; i <= NF; i++) {
                if ($i == 1) {
                    if (T[col] < 0) T[col] = row
                    B[col] = row
                    if (L[row] < 0) L[row] = col
                    R[row] = col
                }
                if (++col == w) { col = 0; row++ }
            }
        }
        END {
            for (x = 0; x < w; x++) if (T[x] >= 0) { add(x, T[x]); add(x, B[x]) }
            for (y = 0; y < h; y++) if (L[y] >= 0) { add(L[y], y); add(R[y], y) }
            if (!points) exit 1
            # Look at the outline as if it were turned straight already
            rough_tilt(); co = cos(ROUGH); si = sin(ROUGH)
            split("", T); split("", B); split("", L); split("", R)
            size = 2 * (w + h); x0 = y0 = size; x1 = y1 = 0
            for (k = 1; k <= points; k++) {
                u = X[k] * co + Y[k] * si + h; v = Y[k] * co - X[k] * si + w
                i = int(u + .5); j = int(v + .5)
                if (!(i in T) || v < T[i]) T[i] = v
                if (!(i in B) || v > B[i]) B[i] = v
                if (!(j in L) || u < L[j]) L[j] = u
                if (!(j in R) || u > R[j]) R[j] = u
                if (i < x0) x0 = i
                if (i > x1) x1 = i
                if (j < y0) y0 = j
                if (j > y1) y1 = j
            }
            for (i = x0; i <= x1; i++) if (!(i in T)) T[i] = B[i] = -1
            for (j = y0; j <= y1; j++) if (!(j in L)) L[j] = R[j] = -1
            W = x1 - x0 + 1; H = y1 - y0 + 1
            if (W < 80 || H < 80) exit 1   # 2 cm
            a = int(x0 + .2 * W); b = int(x1 - .2 * W); c = int(y0 + .25 * H); d = int(y1 - .25 * H)
            line(T, a, b); slope[1] = SLOPE;  at[1] = AT; weight[1] = (b - a) * FIT; fit[1] = FIT
            line(B, a, b); slope[2] = SLOPE;  at[2] = AT; weight[2] = (b - a) * FIT; fit[2] = FIT
            line(L, c, d); slope[3] = -SLOPE; at[3] = AT; weight[3] = (d - c) * FIT; fit[3] = FIT
            line(R, c, d); slope[4] = -SLOPE; at[4] = AT; weight[4] = (d - c) * FIT; fit[4] = FIT
            # Three clear sides that agree within 2 degrees will do
            for (i = 1; i <= 4; i++) {
                if (fit[i] < .5) { unclear = i; missing++; continue }
                all += weight[i]; s += weight[i] * slope[i]
            }
            if (missing > 1) exit 1
            s /= all
            for (i = 1; i <= 4; i++)
                if (i != unclear && (slope[i] - s > .035 || s - slope[i] > .035)) exit 1
            # One side may be somewhere else than it seemed: it was unclear, or
            # there is something more than 4 mm outside it (as when the sheet
            # starts at the edge of the scan, and its text was taken for it).
            # That side goes to the outermost point, so nothing is cut off.
            far[1] = outermost(T, x0, x1, s, -1); far[2] = outermost(B, x0, x1, s, 1)
            far[3] = outermost(L, y0, y1, -s, -1); far[4] = outermost(R, y0, y1, -s, 1)
            for (i = 1; i <= 4; i++) {
                out = (i % 2) ? at[i] - far[i] : far[i] - at[i]
                if (i != unclear && out <= 16) continue
                if (moved++) exit 1
                at[i] = far[i]
            }
            lean_by = atan2(s, 1); tilt = ROUGH + lean_by; degrees = tilt * 57.29578
            if (degrees > max_tilt || degrees < -max_tilt) exit 1
            u = (at[3] + at[4]) / 2 - h; v = (at[1] + at[2]) / 2 - w
            printf "%.3f %.2f %.2f %.2f %.2f\n", degrees, u * co - v * si + .5, u * si + v * co + .5,
                (at[4] - at[3] + 1) * cos(lean_by), (at[2] - at[1] + 1) * cos(lean_by)
        }'
}

# side_edges IMAGE DPI WIDTH HEIGHT - "LEFT RIGHT TOP BOTTOM": how many pixels to
# cut from each side of a straight sheet, up to its outermost sharp change of
# brightness within 3 mm. The mask is a bit larger than the sheet.
side_edges() {
    local depth=$(($2 * 3 / 25)) across="$(($4 * 6 / 10))" along="$(($3 * 6 / 10))"
    local x=$(($3 / 5)) y=$(($4 / 5))
    # Four rows of DEPTH pixels, each the average of a strip, from outside in
    magick "$1" -depth 8 \
        \( -clone 0 -crop "${depth}x$across+0+$y" +repage -scale "${depth}x1!" \) \
        \( -clone 0 -crop "${depth}x$across+$(($3 - depth))+$y" +repage -scale "${depth}x1!" -flop \) \
        \( -clone 0 -crop "${along}x$depth+$x+0" +repage -scale "1x$depth!" -rotate -90 +repage \) \
        \( -clone 0 -crop "${along}x$depth+$x+$(($4 - depth))" +repage -scale "1x$depth!" -rotate -90 -flop +repage \) \
        -delete 0 -append -compress none ppm:- |
        awk -v step="$(($2 / 100 + 1))" -v n="$depth" '
            NR > 3 { for (i = 1; i <= NF; i++) v[k++] = $i }
            END {
                for (row = 0; row < 4; row++) {
                    split("", diff); max = cut = 0
                    for (x = 0; x + step < n; x++) {
                        for (c = 0; c < 3; c++) {
                            i = (row * n + x) * 3 + c
                            d = v[i + step * 3] - v[i]; if (d < 0) d = -d
                            if (d > diff[x]) diff[x] = d
                        }
                        if (diff[x] > max) max = diff[x]
                    }
                    if (max >= 8) for (x = 0; x + step < n; x++) if (diff[x] >= .4 * max) { cut = x + int(step / 2); break }
                    printf "%d%s", cut, row < 3 ? " " : "\n"
                }
            }'
}

# fix_edges IMAGE DPI STRAIGHTEN - cut out the sheet or card on this page and,
# when STRAIGHTEN is true, turn it straight. Fails, and leaves the page whole,
# when its edges can't be found.
fix_edges() {
    local image=$1 dpi=$2 fit tilt x y w h left right top bottom
    fit=$(edge_mask "$image" "$dpi" | fit_edges) || return 1
    read -r tilt x y w h < <(awk -v d="$dpi" -v straighten="$3" '{
        k = d / 100; a = $1 / 57.29578; s = a < 0 ? -sin(a) : sin(a); w = $4; h = $5; t = $1
        if (straighten != "true") { w = $4 * cos(a) + $5 * s; h = $5 * cos(a) + $4 * s; t = 0 }
        printf "%.3f %.2f %.2f %d %d\n", -t, $2 * k, $3 * k, w * k + 1, h * k + 1 }' <<< "$fit")
    magick "$image" -virtual-pixel edge -set option:distort:viewport "${w}x$h+0+0" \
        -distort SRT "$x,$y 1 $tilt $((w / 2)),$((h / 2))" +repage "tiff:$image.cut" || return 1
    if [ "$3" = true ]; then
        read -r left right top bottom < <(side_edges "$image.cut" "$dpi" "$w" "$h")
        [ -n "$bottom" ] || return 1
        edit_page "$image.cut" -crop "$((w - left - right))x$((h - top - bottom))+$left+$top" +repage || return 1
    fi
    mv -f "$image.cut" "$image"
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
