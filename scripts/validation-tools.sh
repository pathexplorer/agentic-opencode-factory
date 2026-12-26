# Sourced by oc-fix, oc-lint and oc-test.
run_tool() {
    if [[ -e .venv || -L .venv ]]; then
        if [[ ! -f .venv/pyvenv.cfg || ! -x .venv/bin/python3 ]]; then
            echo "[FAIL] Invalid .venv; cannot run $1" >&2
            return 1
        fi
        .venv/bin/python3 -I -m "$@"
    elif command -v "$1" >/dev/null; then
        "$@"
    else
        python3 -I -m "$@"
    fi
}
