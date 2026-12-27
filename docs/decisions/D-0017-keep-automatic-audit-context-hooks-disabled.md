---
id: D-0017
title: Keep Stage 10D automatic audit context hooks disabled
date: 2026-12-27
status: accepted
session: ses_d472ec821ffeU8QDs0LrQQLL3Q
supersedes: none
superseded_by: none
scope: [Stage 10D, invariant-audit, docs/stage-10c-audit-benchmark.md]
revisit_if: "Repeated comparisons with identical external references show that a short deterministic fact summary improves detection or cuts input tokens by at least 25% without reducing detection."
---

## Context

Stage 10C tested the reviewed audit skill on a historical factory target and a fresh fixture. Both treatment runs loaded the skill, but neither outscored its control. One run per arm and different tool and cache usage limit the token comparison; no arm received an automated fact summary (`docs/stage-10c-audit-benchmark.md:19–26,45–62,64–78`).

## Decision

Leave automatic context hooks disabled and keep `invariant-audit` available on demand under D-0016 (`docs/stage-10c-audit-benchmark.md:96–103`).

## Alternatives

### Enable automatic context hooks now

**Rejected because:** Both factory runs missed the historical 3/3 target, the skill added no fixture detections, and the benchmark did not test the proposed automated fact collection (`docs/stage-10c-audit-benchmark.md:45–52,73–78,96–103`).

**Revisit if:** Repeated comparisons of a short deterministic fact summary against the unchanged control, using identical external references, show better detection or at least 25% lower input-token usage without worse detection (`docs/stage-10c-audit-benchmark.md:73–78,96–103`).

## Consequences

Auditors can still load the reviewed skill on demand. Automated fact collection remains untested and needs its own controlled comparison before rollout (`docs/stage-10c-audit-benchmark.md:73–78,96–103`).

## Evidence (path:line / commit / quote)

- `e6d48e3`; `docs/stage-10c-audit-benchmark.md:45–62,73–78,96–103`.
- Transcript: “Stage 10D stays off.”
