# Stage 10A: validate the exact factory delivery tree — GO WITH CHANGES

`finish` validates the live project and then commits HEAD plus only the reviewed
paths. A disposable reproduction made `oc-test` require an unselected file:
the gate passed and the resulting commit omitted that file. Leaving validation
in place cannot establish that the selected delivery passes on its own.

## Scope and acceptance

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

## Feasibility and risks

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
