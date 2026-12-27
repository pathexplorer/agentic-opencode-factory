# Stage 10A: detect stale factory images

Host feasibility: rootless Podman 5.7.0 returned the build label and image ID
from inspect, `image exists` returned `1` for an absent image, and a scratch
build accepted a tar context containing a Dockerfile on stdin. The current
local image's script byte hashes match the checkout, but it has no fingerprint.
It will be treated as unmarked and require the one-time rebuild.

## Engineer

1. **Use one source of truth for build inputs.** In `bin/autoopencode`, use the
   existing host Python 3 in isolated mode to write a deterministic,
   uncompressed tar context to a private regular temporary file. Include only
   `Dockerfile` and `scripts/`, the sole source copied by the current Dockerfile.
   The current script directory is flat: accept regular files, reject symlinks
   and other unsupported types, and fail clearly on unreadable or missing
   inputs. Write sorted relative member paths and preserve file permission
   bits; normalize archive ownership and mtimes. Hash the exact archive bytes
   together with a versioned, unambiguously framed `OPENCODE_VERSION` argument
   (default `latest`). Keep context and fingerprint rules together; any future
   Dockerfile change that adds context inputs must update them together. No
   profile, helper, project, Git metadata or credential store enters the
   archive.

   Feed that same archive to `podman build ... -` on stdin, with the same version
   argument, for first build and rebuild. Preserve Podman's existing build pull
   policy so a first build can fetch a missing base image. An edit during a
   build can make its result stale at the next invocation, but cannot make
   the label describe different bytes from the build context. The IID file is
   a separate private regular file. Unlink the known temporary files on success
   and failure, including before an `exec` into Podman; no staging directory
   or recursive cleanup is needed. Report snapshot errors without building or
   running.

2. **Make one local image decision per invocation.** Use a versioned factory
   image label for the fingerprint. For commands that may reuse the image,
   distinguish the documented exit codes of `podman image exists`: `0` means
   present, `1` means absent, any other code is a Podman error. If present,
   inspect the tag once and read both its full image ID and label from that
   same response. Validate the response before using the ID. A missing label
   is an unmarked legacy image; a nonmatching label is stale. An inspect error
   (including a tag disappearing after a successful existence probe) or
   malformed response is an error, never a reason to build. Use short,
   actionable diagnostics without forwarding raw inspect or auth output.

   Use the verified immutable ID in the doctor auth check, setup login,
   import container and final project container. An import and its following
   launch must use the same ID. Run locally with `--pull=never`; if the ID
   disappears, surface failure without retrying by tag. When a missing-image
   path builds, get the full ID from Podman's `--iidfile` and verify the
   fingerprint by inspecting that ID once, without re-reading the tag.
   Normalize the `sha256:` prefix emitted by the IID file; the rootless
   Podman 5.7.0 inspect template returns a bare ID. A
   concurrent tag change therefore cannot substitute another image at launch.

3. **Keep the command flows explicit.**

   | Command | Missing image | Fresh image | Stale or unmarked image |
   |---|---|---|---|
   | `doctor` | Direct the user to `setup`; do not build | Run the existing provider connection check by ID | Direct the user to `rebuild`; skip the auth check |
   | `setup` | Build and then sign in | Sign in by ID | Direct the user to `rebuild`; do not build or sign in |
   | `new`, `from`, `clone`, `resume` | Preserve first-build behavior, then proceed | Proceed by ID | Direct the user to `rebuild`; do not create or import a project |
   | `rebuild` | Build explicitly | Build explicitly | Build explicitly |
   | `status` | Read saved state on the host | Same | Same |

   For all reuse paths, a Podman probe or inspect error stops the invocation
   before build, run, project creation, or import staging. Keep the existing
   profile, path and private storage checks for the commands that use them;
   root/project storage initialization may still precede first build.
   `status` continues to exit through the existing offline helper before any
   snapshot, profile or Podman work.

   Parse `rebuild` as a no-operand command. Route it after the common normal-user
   Podman check and before validation or creation of profile, provider storage
   or project paths. Use the shared build routine with stdin redirected from
   the archive, no login, container run, secret flags or credential mounts.
   Let native `podman build` update the factory tag on success; do not remove
   or untag the previous image before building. On failure surface the error
   and do not proceed to sign-in or project work.

4. **Update `README.MD`.** Replace the remove-image and sign-in instructions
   with `autoopencode rebuild`. Document when `doctor` or launch stops, the
   first-build behavior, and use of the same `OPENCODE_VERSION` for rebuild
   and subsequent invocations if pinned. Explain that `latest` is a requested
   build selector and freshness checks are local, with no release lookup on
   launch. Leave the delivery candidate and Landlock code untouched.

## QA

- Extend `fabric_tests/test_launcher.py` with a stateful fake Podman and a
  disposable copy of the launcher inputs where tests mutate files. Keep
  existing profile, auth, import and offline status tests. Exercise matching,
  mismatched, unmarked and missing image states, non-absence probe failures,
  inspect failures/malformed output, and failed builds. Verify distinct
  guidance, no secret output, no implicit rebuild of stale images, and no
  project directory or import staging on a rejected launch. Verify offline
  status with Podman unavailable and bake inputs missing. On actual absence,
  verify doctor stops, setup still signs in after building, and project
  commands retain automatic first build.
- Assert one inspect of the selected image, and only by built ID after an
  automatic build. Simulate a tag change after inspection and after build
  completion; doctor, setup, imports and both launch modes must use only the
  verified ID. A failing run must not retry under the tag. Test that explicit
  rebuild works without profiles, project paths or factory credentials, has
  no auth/run/remove command, and leaves a former image selected on build
  failure. Capture the build's stdin and assert the exact build arg, label
  and allowlisted archive members.
- Check that Dockerfile and script content, path additions/removals/renames,
  mode and requested-version changes affect the fingerprint. Bind-mounted
  assets, unrelated files, order and mtime changes must not affect it.
  Edit the source before fake Podman reads its stdin and verify the build
  reads the original snapshotted bytes and the next invocation detects
  staleness. Exercise unsupported input and temporary-file cleanup on success
  and failure.
- Run `bash -n bin/autoopencode` and
  `python3 -m unittest discover -s fabric_tests` as a normal user so launcher
  tests are not skipped. Use rootless Podman to smoke-test native behavior
  with a tiny local fixture image under a separate, unique QA tag (or the
  actual launcher in isolated Podman storage). Verify the missing/present
  exit codes, image ID and labels from inspect, stdin tar context, the IID file,
  running by a previously inspected ID after moving the QA tag, and preservation
  of the previous QA tag after a deliberate build failure. Use no provider
  mounts or credentials, and never build, remove or retag the production image
  in this test. Report the checks actually run and any host blocker.
- For host precommit and coverage runs, link the bootstrapped `.venv` into the
  isolated checkout and leave `OC_VALIDATION_SCRATCH` unset. The initial QA
  attempt set it to an output-only directory, which made the validation wrapper
  require a nonexistent interpreter there before any lint tools could run.

## Previous Stage 10A slice: validate the exact factory delivery tree

### Engineer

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

### QA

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
