#!/bin/bash
# run-all.sh - run every test suite at the same time (each uses its own
# temporary folder) and print their results; fails if any suite fails
# Run: just test   (or: bash tests/run-all.sh [name...])

cd -- "$(dirname -- "${BASH_SOURCE[0]}")" || exit 1
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
if [ $# -eq 0 ]; then
    set -- $(printf '%s\n' test-*.sh | sed 's/^test-//; s/\.sh$//')
    # The app is optional, and so is what its tests need
    if python3 -c 'import pytest, PySide6' 2>/dev/null; then
        set -- "$@" app
    else
        echo "== app: skipped (needs pytest and PySide6)"
    fi
fi
pids=()
for name in "$@"; do
    if [ "$name" = app ]; then
        (cd ../app && exec python3 -m pytest -q -p no:cacheprovider tests) > "$OUT/$name" 2>&1 &
    else
        bash "test-$name.sh" > "$OUT/$name" 2>&1 &
    fi
    pids+=($!)
done
status=0
i=0
for name in "$@"; do
    if wait "${pids[$i]}"; then result=ok; else result=FAILED; status=1; fi
    i=$((i + 1))
    echo "== $name: $result"
    if [ -n "${VERBOSE:-}" ] || [ "$result" = FAILED ]; then cat "$OUT/$name"; else tail -1 "$OUT/$name"; fi
done
exit "$status"
