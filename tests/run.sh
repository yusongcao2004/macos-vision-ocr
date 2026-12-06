#!/bin/sh
set -eu

root=$(CDPATH= cd -P "$(dirname "$0")/.." && pwd -P)
temp=$(mktemp -d)
work=$(CDPATH= cd -P "$temp" && pwd -P)
finish() {
    code=$?
    trap - EXIT
    find "$work" -depth -delete
    if [ "$code" -ne 0 ]; then
        echo "SUMMARY: FAIL"
    fi
}
trap finish EXIT
trap 'exit 1' HUP INT TERM
export TMPDIR="$work" CLANG_MODULE_CACHE_PATH="$work/clang-cache" PYTHONDONTWRITEBYTECODE=1
if [ -z "${PYTHON:-}" ]; then
    case "$(uname -s)" in
        Darwin) PYTHON=/usr/bin/python3 ;;
        *) PYTHON=python3 ;;
    esac
fi

"$PYTHON" -B "$root/tests/portable.py"
if "$PYTHON" -B "$root/tests/native.py" "$work"; then
    echo "SUMMARY: PASS (portable checks and live OCR passed)"
else
    code=$?
    if [ "$code" -ne 77 ]; then exit "$code"; fi
    echo "SUMMARY: PASS (available checks passed; see SKIP above)"
fi
