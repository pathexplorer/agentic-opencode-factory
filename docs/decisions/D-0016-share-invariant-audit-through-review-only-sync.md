---
id: D-0016
title: Share invariant-audit through the reviewed skill baseline
date: 2026-12-27
status: accepted
session: ses_d47bff83fffeO9OY9s2utRjHU3
supersedes: none
superseded_by: none
scope: [container/skills/invariant-audit, bin/oc-sync, skills-baseline.json, solo /audit]
revisit_if: "Review-only updates repeatedly leave the factory and solo audit guidance out of sync."
---

## Context

Factory roles and solo `/audit` need the same way to assess runtime, authority and validation guarantees. The existing sync process distinguishes reviewed skills from `technical-writer`, the only eligible automatic copy (`README.MD:257–282`; transcript Stage 10B plan).

## Decision

Use one `invariant-audit` method in the factory and solo OpenCode. Keep the two installed copies under the review-only sync policy: port changes by hand, review the copies, and update the recorded hashes. Keep solo `/audit` on Staff Engineer v1.3 (`422ea39`; transcript Stage 10B completion).

## Alternatives

### Make invariant-audit eligible for automatic copying

**Rejected because:** The session explicitly kept changes to the common method under the existing review-only process; automatic apply is reserved for eligible `technical-writer` changes (`README.MD:264–282`; transcript: “keep skill updates under the current review-only sync process”).

**Revisit if:** Repeated drift shows that manual porting is insufficient and sync can require explicit approval of an audit-method update before applying it.

## Consequences

Both installations use the same review method, but future changes need manual review and hash updates. Offline probes check loading and secret-guard behavior in both environments (`README.MD:273–307`).

## Evidence (path:line / commit / quote)

- `422ea39`; `README.MD:273–293`.
- Transcript: “`invariant-audit` is shared by the factory and solo OpenCode through review-only sync. Solo `/audit` runs with the preserved Staff Engineer v1.3.”
