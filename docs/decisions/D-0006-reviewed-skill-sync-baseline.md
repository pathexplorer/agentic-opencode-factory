---
id: D-0006
title: Sync factory skills through a reviewed hash baseline instead of mounting host skills
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [bin/oc-sync, skills-baseline.json, container/skills, README.MD]
revisit_if: "Skills change often enough that manual review is a bottleneck, or factory skills no longer derive from the host personal config"
---

## Context

Three skills from the user's personal `~/.config/opencode/skills` were ported into the factory
(`bash-context-guard`, `config-manifest`, `technical-writer`). Mounting the host skills
directory directly would mix personal config into the autonomous container, and unmanaged
copies would silently drift.

## Decision

Store independent copies under `container/skills/` mounted read-only into the container.
Manage drift with `bin/oc-sync --check|--diff|--apply`, which compares host and factory
SHA-256 hashes against `skills-baseline.json`; only `technical-writer` may be auto-applied,
and only when its host source changed while the factory copy did not. Other skills stay
review-only.

## Alternatives

### Bind-mount `~/.config/opencode/skills` into the container

**Rejected because:** the factory container is meant to receive only its own reviewed config
(`README.MD:210-218`), and personal skills could carry uncommitted experiments into autonomous
runs.

**Revisit if:** the user wants host skills to be the single live source and accepts that
isolation trade-off.

### Blind copy host skills into the repo on every build

**Rejected because:** upstream edits would enter the factory without review, and local
adaptations could be overwritten. `oc-sync` leaves dual drift pending instead.

**Revisit if:** an automated review/test gate validates skill changes before apply.

## Consequences

`bash-context-guard` and `config-manifest` must be ported by hand after review
(`README.MD:253-261`). `technical-writer` copies are byte-identical and tracked by equal
hashes (`skills-baseline.json:10-13`). `oc-sync` exits with 1 when review is pending and 2 on
errors (`README.MD:247-252`).

## Evidence (path:line / commit / quote)

- `bin/oc-sync:14-21` defines skills and host/factory roots.
- `bin/oc-sync:74-103` computes hashes, diffs and applies only `COPY = "technical-writer"`.
- `skills-baseline.json:1-14` records host and factory digests.
- `README.MD:237-264` documents review commands and usage.
- Transcript: "the container shares the regular OpenCode data directory, including potentially sensitive authentication and session data."
