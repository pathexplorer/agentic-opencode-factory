---
name: bash-context-guard
description: Use before interactive or looping shell scripts, large reports, and binary or minified file inspection.
---

# Bash Context Guard

An interactive `read` loop can repeat its entire menu on EOF. A binary or
minified bundle can emit megabytes in a single line. Limit both elapsed time
and bytes, even for dry runs.

1. Check Bash syntax with `bash -n script.sh`. Inspect prompt handling and
   prefer documented non-interactive options. Ensure `read` failure exits
   the loop. Never pipe blanket approval into a script.
2. Verify EOF safety with a timed, side-effect-free dry run and closed stdin.
   Adapt flags to the script. In Bash, capture the script status immediately:

   ```bash
   timeout 15 ./script.sh --dry-run </dev/null 2>&1 | head -c 20000
   status=${PIPESTATUS[0]}
   ```

   Stop on repeated output, timeout (124), or unexpected failure. A byte cap
   can close the pipe early (141). Supply only known, approved answers when
   prompts are unavoidable.
3. Filter reports and cap output in the same pipeline, including stderr.
   `head -n` and `tail -n` alone cannot bound long lines.
4. Prefer source, documentation or schemas to binary inspection. If necessary:

   ```sh
   timeout 15 strings /path/to/binary 2>&1 | grep -iF 'term' | head -c 20000
   ```

   Never dump raw binaries or entire minified bundles into context.
