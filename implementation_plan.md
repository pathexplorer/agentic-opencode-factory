# Stage 10A: validate the exact factory delivery tree

## Engineer

1. **Prepare the delivery tree before QA.** In `container/factory-git.py`,
   retain the initial `snapshot` entries for the requested files and keep
   the full snapshot as the checkpoint and live-change baseline. After the
   existing index checks, seed a temporary index from initial HEAD (empty on
   an unborn branch), overlay those entries, and remove requested deletions.
   Keep this delivery tree ID and its index. Use a separate scratch index for
   subsequent live checks. Commit the saved tree ID and publish its index with
   the existing lock/ref compare-and-swap only after both gates pass. Keep the
   post-QA live snapshot, HEAD and index checks and the current checkpoint,
   gate interruption and publication recovery behavior.
2. **Materialize raw Git objects.** Use one private temp root anchored outside
   the live project independently of `TMPDIR`, with separate candidate and
   scratch directories. Enumerate the
   delivery tree with NUL-delimited `git ls-tree -rz` and write raw blob bytes
   from `git cat-file`, with Git's executable and symlink modes. Do not copy
   the worktree or use checkout/archive conversions. Preserve all tree entries,
   including unchanged tracked `.opencode/` and other protected paths. Validate
   filename components, refuse unsupported modes/metadata, and check links
   after creating the tree: relative links may stay within the candidate;
   reject absolute, escaping or cyclic links before running any tooling. Do
   not expose live `.git` or helper metadata to the gates.
3. **Provision a fresh validation environment.** Add a validation-only path
   to `scripts/oc-bootstrap`; keep the interactive bootstrap behavior. Install
   into an explicit fresh venv in scratch, outside the scanned tree. For a uv
   project, sync candidate extras and dev dependencies; use `--locked` when
   `uv.lock` is tracked, and discard only uv's generated lock before QA when
   there was no candidate lock. Never use `uv add` in this path. Supply the
    existing five gate packages through the project's dev dependency declarations
    as prepared by normal `oc-bootstrap`; fail clearly if they are missing.
    For requirements
   projects use the current `requirements.txt` / `requirements-dev.txt`
   precedence and resolve with the gate packages; for no manifest install the
   gate packages alone. Verify the isolated tool imports and pytest-cov before
   either gate. Fail clearly on bootstrap, stale lock, or unavailable
   dependencies, including a cold cache in offline mode.
4. **Run and verify the candidate.** Set `cwd` explicitly for bootstrap
   and both baked gates. Use trusted executable paths and a small explicit
   environment: keep `OC_COV_THRESHOLD` and the existing network policy,
   but exclude ambient interpreter, import, package-manager and tool
   configuration overrides. Use scratch for the validation home and any
    environment/cache path overrides. Apply Linux Landlock in the child before
    executing bootstrap and either gate, inheriting the restrictions into uv
    and all subprocesses. Allow read/execute only for the required system
    roots and trusted gate code; allow read/write/create/delete inside the
    exact temp root only, with narrow device exceptions if needed. Do not
    allow the whole temp parent, live workspace, or user home. Require ABI 3
    or later (including truncate and cross-directory rename controls) and
    fail closed if rules cannot be applied. This restricts local project
    dependencies without parsing uv configuration. Keep the helper parent
    unrestricted so it can update progress and publish. Network policy is
    unchanged.
   In `scripts/validation-tools.sh`, require the explicit scratch interpreter
   for factory QA and fail if it disappears; retain ordinary gate behavior
   outside `finish`. Compare the candidate with the saved tree after
   provisioning and immediately after each successful gate, before recording
   it as passed. Detect changed/missing tracked bytes, modes and link targets
   without following links; reject unexpected additions. Put caches and
   coverage outputs in scratch where possible; allow only known generated
   outputs on previously untracked paths. Record provisioning or mutation
    failure without changing the state schema (precommit is the first gate),
    and preserve live HEAD/index and the recovery checkpoint. This is filesystem
    isolation from workspace inputs within the existing container.

## QA

- Extend `fabric_tests/test_factory_git.py` and `test_validation.py`. Adapt fake
  gates to log via the fixture harness, independently of gate `cwd`. Prove a
  live-only file needed by tests fails a partial delivery and passes when
  selected. Check unselected tracked content comes from HEAD, selected
  deletions are absent, raw bytes and executable modes survive attributes,
  tracked `.opencode/` is present at HEAD bytes, and escaping links are refused.
  Exercise setup and both gate failures; distinguish candidate mutation from
  concurrent live modification. Assert failure leaves HEAD/index intact and
  success publishes the tested tree. Keep the existing checkpoint, unborn
  branch, staged index, interruption and CAS tests.
- Cover locked/unlocked uv, requirements and no-manifest setup, unchanged
  candidate manifests, and unavailable dependencies. Plant a live-only
  import in the old venv and set ambient import and uv environment overrides;
  assert these cannot satisfy QA. Check that a candidate-declared external
  local dependency fails too. Check that the real Landlock restriction allows
  candidate access and prevents live reads and writes by gate children. Keep
  fixture bookkeeping in the unrestricted harness. Run
  `python3 -m unittest discover -s fabric_tests`
  and the repository's applicable lint and script checks.
- Build a fresh, separately tagged Podman image to include changed `/opt/oc-scripts`.
  Run rootless with `--http-proxy=false`, a disposable project mounted at
  `/workspace` and the edited helper mounted read-only at `/opt/factory-git.py`
  as in `bin/autoopencode`. Use no provider mounts or credentials. Run real
  `finish` with the baked scripts: first omit the test dependency, then select
  it; verify gate outcomes, HEAD/index on failure, and `delivered` matching live
  HEAD on success. Exercise the provisioning layouts and an offline cold-cache
  failure; use preseeded public dependencies or the normal network for a warm
  success. Report only checks actually run and any container blocker.
