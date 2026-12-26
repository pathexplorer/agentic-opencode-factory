---
id: D-0008
title: Require working project tools and propagate validation failures
date: 2026-12-26
status: accepted
session: ses_d4c16efadffeKTkIkUeQTbdu3l
supersedes: none
superseded_by: none
scope: [scripts/oc-bootstrap, scripts/validation-tools.sh, scripts/oc-fix, scripts/oc-lint, scripts/oc-test]
revisit_if: "The factory supports projects with an explicit optional-check policy and QA can distinguish skipped checks from passes."
---

## Context

Offline bootstrap reported success without any of the five required packages. Lint could also misclassify a failed check as a missing tool and return success (session findings below).

## Decision

Verify the installed tools before bootstrap succeeds. Use one runner for fix, lint and test. If `.venv` exists, require its isolated Python; only look outside it when no project environment exists. Return failures to the caller and run pytest once with coverage enabled (`bbaf63a`).

## Alternatives

### Allow missing tools to count as successful skips

**Rejected because:** The offline reproduction showed that an empty toolchain could appear ready, and the lint skip could hide actual violations.

**Revisit if:** QA records skips separately and a project explicitly marks specific checks optional.

## Consequences

An incomplete `.venv` must be repaired even if global tools work (`scripts/validation-tools.sh:3-12`). Isolated imports may require pytest configuration as documented in `README.MD` at `bbaf63a`.

## Evidence (path:line / commit / quote)

- “I reproduced the bootstrap bug offline: it reported completion with all five required packages missing.”
- “`oc-lint` can treat a real lint failure as a missing tool and report success.”
- `scripts/oc-bootstrap:31-37`, `scripts/validation-tools.sh:1-14`, `scripts/oc-test:8-24` at `bbaf63a`.
