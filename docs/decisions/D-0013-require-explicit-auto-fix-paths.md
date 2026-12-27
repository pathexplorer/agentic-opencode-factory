---
id: D-0013
title: Require and validate explicit file paths for factory auto-fix
date: 2026-12-27
status: accepted
session: ses_d4824a4e6ffe16QuIdL7SGMylH
supersedes: none
superseded_by: none
scope: [scripts/oc-fix, AGENTS.md, agents/Engineer.md, agents/Utility Engineer.md]
revisit_if: "The factory adds an explicitly authorized whole-project formatting assignment and can keep it separate from per-file work."
---

## Context

The old `oc-fix` ran Ruff and isort over `.`. A two-file reproduction showed that it reformatted both files although the assignment covered only one (session: “the current `oc-fix` reformatted both”).

## Decision

Require callers to enumerate their assigned files. Validate every path before invoking either formatter: paths must resolve to existing regular files inside the project, without symbolic links or multiple hard links. Pass only the validated paths to Ruff and isort (`scripts/oc-fix:4–34`, `scripts/oc-fix:38–41`).

## Alternatives

### Keep the no-argument, project-wide default

**Rejected because:** A single-file assignment could rewrite unrelated work; the two-file reproduction confirmed that behavior (session: “That means an agent fixing one file can also rewrite unrelated work”).

**Revisit if:** A whole-project formatting task can be authorized separately and scoped to the entire project.

## Consequences

No-argument calls now fail. One invalid path prevents either formatter from running. Engineer and Utility Engineer must enumerate their assigned Python files; this limits the helper’s scope, not the agents’ other edit or shell permissions (`d1b9031`; session: “Per-assignment restrictions for Engineer, Utility Engineer, and QA need a separate design”).

## Evidence (path:line / commit / quote)

- `d1b9031` — scoped `oc-fix` and updated agent instructions.
- `fabric_tests/test_validation.py:210–260` — literal arguments, missing arguments, invalid paths, and formatter failure.
- Session: “the selected file changed and the unselected file stayed byte-for-byte identical.”
