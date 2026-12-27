# Sourced by oc-fix, oc-lint and oc-test.
run_tool() {
    if [[ ${OC_VALIDATION_SCRATCH+x} ]]; then
        local venv="${OC_VALIDATION_SCRATCH:?missing factory validation scratch path}/venv"
        if [[ ! -f "$venv/pyvenv.cfg" || ! -x "$venv/bin/python3" ]]; then
            echo "[FAIL] Missing factory validation interpreter; cannot run $1" >&2
            return 1
        fi
        "$venv/bin/python3" -I -B -m "$@"
    elif [[ -e .venv || -L .venv ]]; then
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
