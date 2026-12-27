# Stage 10A: detect stale factory images — GO

## Goal and acceptance

- D-0010 and D-0011 rely on validation scripts baked into the image. Today the
  launcher checks only that the image tag exists; leaving that behavior in
  place lets an updated, bind-mounted helper invoke outdated baked scripts.
  In a disposable rootless Podman fixture, the old `doctor` still passed after
  a baked script changed. The existing local image has no input fingerprint.
- Use a deterministic fingerprint of the Dockerfile, baked `scripts/` inputs,
  and requested `OPENCODE_VERSION` as a Podman image label. Use local image
  inspection only. Bind-mounted files and unrelated checkout changes do not
  affect freshness. This detects drift in local inputs; `latest` is a requested
  version selector and does not check remote releases on launch.
- `doctor` and project launches report stale or unmarked images before
  starting a container, and before project creation or import. Run the image
  that passed inspection by ID. Keep offline `status` independent of Podman.
- Provide an explicit, noninteractive rebuild command that does not sign in,
  mount credentials, or remove the former image first. Preserve `setup` as
  the initial build and sign-in entry point and preserve existing first-build
  behavior where no image exists. Never silently rebuild a stale image.
- Keep the candidate QA and Landlock behavior from D-0010 and D-0011. Test
  fresh, stale, unmarked, missing, and failed Podman cases offline, and verify
  native label/inspect behavior in rootless Podman with a separate test image.

## Feasibility gates

1. **VERIFIED:** [Podman build](https://docs.podman.io/en/v5.7.0/markdown/podman-build.1.html)
   accepts a label and applies the tag after a successful build.
   [Podman image inspect](https://docs.podman.io/en/latest/markdown/podman-image-inspect.1.html)
   exposes its labels and image ID. Rootless Podman 5.7.0 preserved a test
   label across build and inspection. The installed factory image has the
   current script bytes but no freshness label.
2. **LIKELY:** The Dockerfile currently copies only `scripts/`. Keep the code
   that defines the fingerprint and the build context aligned. Highest risks
   are stamping a label for different inputs during a concurrent checkout
   edit, using a retagged image after inspection, and treating an inspection
   error as a missing image. Cover these using local Podman and existing host
   tools; avoid a daemon or new dependency. Legacy images require a rebuild.
3. **VERIFIED:** A direct Podman build can replace the tag without removing the
   old image first, provided it uses the same inputs and label. If fingerprinting
   or inspection fails, stop with an actionable message rather than running an
   unverified image.

## Previous Stage 10A slice: exact factory delivery tree

`finish` validates the live project and then commits HEAD plus only the reviewed
paths. A disposable reproduction made `oc-test` require an unselected file:
the gate passed and the resulting commit omitted that file. Leaving validation
in place cannot establish that the selected delivery passes on its own.

### Scope and acceptance

- Construct the candidate from HEAD and the explicit paths, including deletions,
  before running QA. Materialize its contents in one temporary directory outside
  the live project. Invoke the existing precommit and test gates there.
- Deliver only the tree that passed both gates. Leave the live worktree, partial
  delivery, checkpoint recovery, interrupted/publication behavior, and index
  checks intact. Existing tracked protected files, including `.opencode/`,
  stay at their HEAD contents. Never bring in live ignored or unselected files.
- Provision a fresh Python validation environment using candidate dependency
  inputs and existing tooling. Do not reuse the worktree's environment or mutate
  candidate manifests to make validation pass. Cover current project layouts
  (uv project, requirements, and no manifest) and recognize a cold cache.
- Constrain the bootstrap and both gates with Linux Landlock in the existing
  rootless container. Permit the candidate, scratch space, trusted gate code
  and required system/toolchain files. Deny filesystem access to the live
  workspace and other user project paths. Fail closed if enforcement cannot
  be enabled; do not broaden container privileges or change network policy.
- Prove that a live-only dependency cannot validate a partial delivery and that
  selecting it can pass. Cover preservation of tracked protected files and
  rejection of candidate mutation. Exercise the baked gate scripts and helper
  together in Podman before reporting container behavior as verified.

### Feasibility and risks

- **VERIFIED:** Git can materialize objects separately from the live index and
  worktree. [Checkout attributes](https://git-scm.com/docs/gitattributes) can
  transform bytes, and [archive attributes](https://git-scm.com/docs/git-archive)
  can omit files. Use Git's object data or prove an equivalent exact checkout.
- **LIKELY:** [uv](https://docs.astral.sh/uv/concepts/projects/sync/) can prepare a
  project-local fresh environment using the existing image and toolchain. Verify
  dependency resolution and preserve the existing network policy. A live
  editable install, source path or environment override must not satisfy QA.
- **VERIFIED:** The existing rootless Podman image exposes Landlock ABI 8. A
  child process allowed to read a candidate directory was denied a read of a
  sibling live directory after applying the ruleset. uv and the real gates
  under these restrictions remain to be verified.
- **Highest risk:** Candidate gates see live source through an environment
  override, editable install, or escaping file link. Next: gates alter candidate
  files; or a failed setup is mistaken for a passed gate. Record failures and
  preserve HEAD and the index. Retain the current guard against concurrent live
  worktree changes and the existing publication compare-and-swap.
- **Fallback:** If exact materialization or fresh setup fails, block delivery with
  a clear error. No live-worktree fallback, new daemon or orchestration layer.
