# Factory role enforcement and exact delivery approval

Approved scope: the first section of `approved_spec.md`. Baseline: `d75aa10`.
Use the existing factory helper, OpenCode V2 configuration, and validation
pipeline. The boundary is a trusted project with one writer and normal model
tool entry points. Project code and the operator run as the same container user;
role rules are not an OS sandbox or a proof of the caller's identity.

## Engineer: bind approval to what QA can publish

1. Keep the existing `finish -m MESSAGE -- FILE ...` interface and introduce
   `review -- FILE ...` and
   `approve --branch REF --head HEAD_OR_UNBORN --tree TREE -- FILE ...`. QA first
   prepares its changes, records phase `qa`, and returns the complete literal
   task paths, including deletions. TechLead obtains a tree from `review`,
   inspects the selected changes (including complete untracked files), then
   explicitly calls `approve` with that review's branch, HEAD, tree ID and
   paths. TechLead gives
   QA a separate delivery-only assignment, with the same paths and reviewed
   commit message. QA does not edit or reset the phase in this assignment.
   After `finish`, QA and TechLead check `delivered` against live HEAD; check
   `HEAD^{tree}` against the approved ID as well. A request to install test
   dependencies goes back through TechLead to an engineering role, then back
   to QA preparation before a fresh approval.
2. Share literal argument validation and candidate construction across all
   three commands. Require an initialized factory checkpoint, a local branch,
   QA phase, the existing clean-index checks and a nonempty delivery diff.
   Support an unborn local branch and tracked deletions. Use the existing
   raw-byte snapshot and a temporary delivery index seeded from HEAD; only the
   requested paths can overlay or remove entries. Validate every selected
   path as today, including protected files, secrets, ignored paths, symlink
   parents, and mixed staged state. Git may deduplicate writes to its object
   store, but `review` must leave the checkpoint ref, branch, live index,
   worktree and progress untouched. It reports the project, full branch, HEAD
   and tree ID. `approve` checks the explicit branch and HEAD from review
   (including a same-HEAD branch switch), recomputes the tree, checks it
   against the explicit full tree ID, and rechecks branch/HEAD and index
   before recording.
   Neither command invokes gates. A changed unselected path may affect a
   checkpoint, but must never become part of the approval or delivery.
3. Use a single atomic record in `.factory/state.json`, not a token passed in
   the prompt or a second metadata file. Read legacy v1 exactly as today and
   treat it as having no approval; support v2 with a strictly validated
   nullable approval field. New saves can use v2; host `status` reads both,
   including legacy pending/delivered or interrupted records. An approval
   contains the full branch, candidate tree ID and a SHA-256 digest of the
   sorted, NUL-delimited literal path set using existing filesystem byte
   encoding. Bind the project and baseline HEAD through the enclosing fields
   already validated against the factory project and live HEAD. Require the
   right Git object ID length and canonical ref/digest syntax. Paths with
   spaces remain supported; order does not matter. Keeping path lists out of
   progress preserves the existing state size limit; check the serialized
   size before writing so even an unusual ref cannot create unreadable
   progress. `status` may summarize
   the approved tree, without storing commit messages, raw paths, or output.
   The command's status is authoritative; `report.md` remains a derived
   summary, never proof of approval.
4. `finish` first honors existing pending/HEAD-drift stops. Check for approval
   and compare project, branch, HEAD and literal path-set digest before
   preparing the candidate; compare the prepared tree before checkpoint
   publication, progress changes or gates. Missing/mismatched approval must
   leave existing progress, refs, index and gate history alone; ordinary Git
   object creation during candidate preparation is harmless. Consume approval
   with an atomic progress write before checkpoint/gate side effects on an
   accepted attempt, so a failed gate or interruption cannot replay it.
   Explicit phase changes and the launcher's fresh checkpoint clear unused
   approval; checkpoints still preserve previous gate outcomes and do not
   resume delivery. A rejected mismatch requires TechLead review, not a QA
   retry. Pending publication takes precedence over every mutation, including
   approval. Preserve existing stops and retry limits; no automatic recovery
   of pending or interrupted delivery.
5. Pass the very same prepared tree and delivery index through Landlock
   bootstrap, `oc-precommit`, `oc-test`, and `commit-tree`. Preserve checks for
   candidate mutation, full live snapshot drift, index drift and branch/HEAD
   compare-and-swap, as well as `index.lock`, `publication/pending` and
   `delivered` sequencing. A change to selected files after approval cannot
   change the approved Git object; a different live candidate must be rejected
   before gates. Keep role authorization at the OpenCode tool boundary; the
    helper remains callable by an operator in a trusted container and does not
    accept an alleged role argument or environment variable.

   TechLead reviewed the helper diff and verified in a disposable offline
   container that unapproved and stale candidates leave progress, checkpoint
   and live index untouched, including an unborn branch. The Engineer also
   exercised successful exact-tree publication through Landlock with fixture
   gates; QA still needs to update and run the permanent regression suite.

## Engineer: make normal tool entry points honor the handoff

6. Put explicit ordered `deny "*"` then scoped allow rules for `shell`, `edit`
   and `subagent` in all five agent definitions. Preserve existing exact
   planning inspections and add only necessary Git reads (including exact
   `git rev-parse --verify HEAD^{tree}` in the scanner form verified against
   the image). Prefer `read`/`glob`/`grep` to broad shell reads. Match helper
   subcommands at their fixed executable and argument prefix, and exercise
   scanner-produced resources rather than assuming quoting/compound-command
   behavior. Keep the allowlist aligned with instructions:

   | Role | Project edits | Shell additions / handoff |
   |---|---|---|
   | TechLead | Existing two plans | Existing inspection and `phase intake`; `review` and `approve` only here; only this role can call the four named children |
   | Architect | `implementation_plan.md` | Existing status and `phase design` |
   | Engineer | Source, source docstrings, implementation scripts and dependency files such as `pyproject.toml` and `uv.lock`; exclude plans, QA paths and protected configuration | `phase implementation`, `oc-env-check`, status, exact `oc-bootstrap`, explicit `oc-fix -- FILE ...`, exact `oc-lint` |
   | Utility Engineer | Same implementation path class; TechLead narrows the assignment in the handoff | No phase change; `oc-env-check`, status, exact `oc-bootstrap` and explicit `oc-fix -- FILE ...` |
   | QA | Test directories/fixtures and conventional test names, `docs/`, conventional README files, literal `.env.example` at root or below | `phase qa` during preparation, safe status/inspection, `finish -m ... -- ...` only here; no live bootstrap, auto-fix, or arbitrary test runner |

   For QA, enumerate test roots (`tests/`, `test/`, `fabric_tests/`, with nested
   equivalents as needed), conventional colocated test basenames, and docs
   locations; use corresponding exclusions for both engineering roles. Keep
   dependency manifests, runtime configuration, and planning files outside QA
   allowances even when located under docs or tests. V2 `*` crosses `/`;
   include root and descendant cases explicitly and test negative lookalikes.
   These are static path classes, not dynamic per-assignment authorization.
   Keep exact bootstrap engineering-only: normal `oc-bootstrap` can change
   dependency files. QA's actual gates go through `finish`.
7. Preserve shared credential rules and move cross-role hard denials into
   identical global V2 policy tails in both profiles. At minimum hard-deny
   direct push forms, direct edits of `.factory`, `.git` and OpenCode runtime
   config/definitions (root and nested), external locations/tools not
   required by the workflow, Code Mode (`execute`), browser and MCP. Preserve
   the literal `.env.example` exception and the existing content checks.
   Verify any required external path for the mounted helper with the real
   scanner; scope an exception to the read-only trusted mount as narrowly as
   the runtime permits. Disable unneeded interactive primary built-ins through
   V2 agent config so an operator does not land in an unrestricted role by
   accident; launch the intended TechLead explicitly where the CLI supports
   it. Keep the launcher verification exact: expect precisely the provider
   deny-all/allow-selected statements, followed by the reviewed identical
   non-provider statements. Reject extra or reordered rules, mismatched model
   prefix and legacy/experimental policy additions. Keep `status` independent
   of Podman and preserve the image, setup and import flows.
8. Check where V2 actually dispatches tools. Denying `execute` exposes its
   underlying tools directly; it is not sufficient. In the already-mounted
   `container/plugins/secret-guard/index.js` tool-before hook, block any
   exposed session move and worktree mutators that lack action checks, using
   the runtime tool IDs verified by the fixture. Verify that write, patch
   (including every path in a mixed patch), shell and child dispatch use
   the native action checks. Disable automatic formatting/snapshots if the
   effective runtime can otherwise trigger unreviewed writes. Prevent project
   configuration from replacing roles or adding executable tool surfaces:
   verify a supported project-config suppression switch covers config, agent
   overrides, tool and plugin discovery; if it does not, use a small launcher
   preflight to stop before starting OpenCode on conflicting project runtime
   definitions. Preserve project source, inert tracked settings and normal
   `AGENTS.md` instructions. Permit only the existing trusted factory plugin
   via supported policy/source matching if runtime verification confirms the
   exception. Do not equate absence in a catalog with a checked denial when
    a tool is still callable. Test which controls remain effective with a
    benign conflicting project configuration.

    TechLead verified in the offline factory image (OpenCode 2.6.7) that
    `OPENCODE_CONFIG_PROJECT_DISABLE=1` suppresses a disposable repository's
    `opencode.json` username and `.opencode/agents/` marker while both are
    discovered with the switch unset. Both `mini` and `run` support `--agent`.
    Still verify plugin discovery and how to retain normal project
    `AGENTS.md` guidance before selecting the launcher mechanism.

    The implementation handoff verified that project plugins are suppressed
    and explicitly including `/workspace/AGENTS.md` restores root guidance;
    nested guidance still loads on read. Both profiles accept the required
    factory helper calls for the intended roles. It also exposed a native V2
    edit-path gap: native permission checks can authorize a symlink by its
    alias. Reject linked mutation targets through the existing trusted guard,
    covering parent and leaf links, hard-linked files, and patch destinations.
    Keep read behavior and edits to ordinary new files intact.

9. Inspect allowlisted commands for indirect writes. `oc-fix` currently
   checks project-local file identity, not ownership of the path class. Keep
   its existing host interface; constrain the factory model call to literal
   implementation Python paths using the existing trusted plugin hook if
   native rules cannot express every argument, or a confined mode of the
   existing script if it can be selected without exposing the unrestricted
   mode. Keep the path-class regression examples shared with the edit-rule
   checks. Verify benign unmatched commands, compound forms and shell
   redirection fail before mutation. If the scanner accepts shell syntax
   around otherwise allowed commands, add a small fail-closed check at the
   existing tool/shell hook for the supported plain command forms; do not
   widen the allowlist to arbitrary interpreters or implement a second
   general shell parser. Trusted lint/dependency tools still run project code
   with the shared user's authority; gates in `finish` retain Landlock.
   Stop for manual review if the real V2 version cannot enforce the normal
   tool boundary without a larger redesign.
10. Update `AGENTS.md`, the role bodies and the delivery/permissions sections
    of `README.MD` in step with the configuration. Explain preparation vs.
    approval vs. delivery, one-writer recovery, test/dependency ownership and
    the trusted-code boundary. Keep explicit user intake/verdict confirmation
    and local-only delivery. No new daemon, external dependency, approval
    service, or secret in progress.

## QA: prove the helper and runtime separately

- Extend `fabric_tests/test_factory_git.py`. Give existing success and gate
  regression fixtures an explicit test-only prepare/review/approve setup;
  keep raw `finish` assertions for denied calls, and direct `review` assertions
  for invalid candidates that cannot earn approval. No production test bypass
  or legacy implicit approval. Exercise valid/invalid v1 and v2 progress,
  pending and gate interruption, missing approval, wrong expected review ID,
  project/HEAD/branch drift, path mismatch with the *same* tree (include an
  unchanged path), reordered paths, identical tree with deletions and a
  filename containing spaces, plus drift in selected content or executable
  bit. Check denial leaves gate markers, refs, state and index untouched,
  stale data cannot publish, failed/consumed approval requires a fresh review,
  and unselected changes stay outside the approved tree. Compare the commit's
  tree ID against the approved ID. Keep the existing Landlock tests and
  interrupted-publication fixtures live.
- Update `fabric_tests/test_launcher.py` and `test_delegation.py` for policy
  ordering, configuration rejection, and the five rule sets. Keep these
  as fast unit checks, not evidence that V2 enforces the rules. Register a
  credential-free, network-disabled Podman acceptance probe using the loopback
  streaming provider from `fabric_tests/offline_guard.py`. Use the image's
  actual `opencode --standalone run --auto`, synthetic repos/config and fresh
  data directories. Keep permission arrays, role files, global policies and
  plugin identical to production. Prefer routing a probe model through the
  currently selected provider ID with test-only transport settings; if that
  cannot use a compatible loopback protocol, substitute just the provider ID
  pair/model transport in an isolated profile copy and test exact production
  provider verification separately. Neither route tests real provider auth.
- Drive the runtime matrix through TechLead and real named child sessions
  sequentially, with scripted tool replies tied to each handoff and result,
  rather than turning a subagent into a primary or using a permissive mock
  permission engine. For each profile prove allowed planning edit/phase,
  Engineer implementation/dependency edit and Utility boilerplate work, QA
  test/doc/literal template edits, approvals and one QA delivery. Include
  representative wrong-role phase/approval/finish/delegation, QA source or
  manifest edits, engineering QA file edits, external/protected mutation,
  direct push, a compound shell case, and the indirect tool surfaces above.
  Exercise the edit surfaces actually exposed by the profile models (GPT
  patch and other-provider write/edit where offered). Validate tool outcomes
  and filesystem/ref evidence; an omitted tool, schema mismatch or a flaky
  provider turn must not count as a denial. Use safe synthetic state and
  innocuous calls only, with bounded output and timeouts.
- Use deterministic fixture gates outside `/workspace` for the offline
  role-to-delivery round trip, with the real helper and Landlock and assertions
  about the exact files the gates see. Keep baked-script validation separate:
  use the existing validation tests and, where needed, a disposable fixture
  with pre-provisioned offline dependencies for a true baked-gate smoke run.
  Label fixture gates as such. Verify the actual tool/policy matrix before
  claiming enforcement; record OpenCode version and any missing evidence.
  If a baked script changes, validate it and the image freshness path; do
  not run the live launcher against a user's factory project.

## Verification

- 79 Python regression tests and 3 Node guard tests passed. The Python suite
  covers stale and consumed approval, v1 state reads, and recovery and
  Landlock gates. The guard checks cover linked targets and ordinary edits.
- QA and TechLead independently ran `fabric_tests/offline_roles.py` on
  OpenCode 2.6.7. Both profiles passed with a real TechLead primary, named
  child sessions, and a loopback provider that retained each profile's model
  ID suffix. The OpenAI profile used `patch`; OpenRouter used `write`.
- QA alone published the approved tree through the production helper and
  fixture gates under Landlock. The unselected live edit stayed outside the
  commit. Wrong-role edits and delivery commands, direct push, compound shell
  and session move were denied. Engineering's native delegation tool was
  absent from its tool catalog. Live provider sign-in and real project
  dependencies were outside the offline check.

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
