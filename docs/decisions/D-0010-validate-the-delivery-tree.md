---
id: D-0010
title: Validate and publish the same Git tree for partial deliveries
date: 2026-12-27
status: accepted
session: ses_d484e4767ffej1cCOLbzqkF5V0
supersedes: none
superseded_by: none
scope: [container/factory-git.py, fabric_tests/test_factory_git.py]
revisit_if: "The factory drops partial delivery or can validate the exact commit object through a simpler native Git mechanism without checkout transformations."
---

## Context

The session reproduced a false pass: “`oc-test` passed because it could see an unselected file, then `finish` delivered a commit without that file.” Partial delivery still needed to preserve unrelated workspace edits (`implementation_plan.md:5-14`).

## Decision

Build the candidate from initial HEAD plus selected changes, materialize its raw Git objects in a private directory, and run QA there. Publish the saved tree only after QA and the existing live-state checks pass (`4699fbf`; `container/factory-git.py:364`, `container/factory-git.py:532`, `container/factory-git.py:552`).

## Alternatives

### Run QA in the live workspace

**Rejected because:** An omitted dependency can satisfy the tests without being present in the delivered commit (session reproduction above).

**Revisit if:** Partial delivery is removed and the system can prove the live test inputs are exactly the tree it will publish.

### Materialize the candidate with ordinary checkout or archive

**Rejected because:** As noted in the session, “checkout attributes ... can change file bytes”; the plan requires raw blob bytes, stored modes, and unchanged tracked `.opencode/` entries (`implementation_plan.md:15-25`).

**Revisit if:** A Git-native materializer is verified to preserve all supported blobs, modes and links without applying attributes or filters.

## Consequences

Partial delivery remains supported, but QA now pays for materializing and checking a separate candidate directory. Unsafe candidate links or unsupported tree entries are refused rather than tested against a different filesystem view (`implementation_plan.md:15-25`, `implementation_plan.md:58-65`; `4699fbf`).

## Evidence (path:line / commit / quote)

- `4699fbf`; `fabric_tests/test_factory_git.py:401` and `fabric_tests/test_factory_git.py:452`.
- Rootless Podman report: “omitting a required fixture blocked delivery; selecting it passed, and the committed tree matched the validated tree.”
