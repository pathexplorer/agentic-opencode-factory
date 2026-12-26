---
id: D-0007
title: Restrict factory launches to TechLead and review one handoff at a time
date: 2026-12-26
status: accepted
session: ses_d4c2766ebffeasOtDJUL4eeE21
supersedes: none
superseded_by: none
scope: [AGENTS.md, agents, fabric_tests/test_delegation.py]
revisit_if: "A live run shows overlapping assignments or skipped reviews despite the launch restrictions."
---

## Context

Engineer could bypass the coordinator for boilerplate. Concurrent writes and duplicate delivery were the main risks (approved_spec.md:3–6,14–15).

## Decision

Allow only TechLead to launch the four named children. Deny child launches, require explicit returns and review each result before dispatching again. Keep sequence in shared instructions and stop on ambiguous handoffs (implementation_plan.md:3–11).

## Alternatives

### Let Engineer delegate directly to Utility Engineer

**Rejected because:** The direct route bypassed TechLead’s review and contradicted the shared rule: “Engineer and Utility Engineer instruct each other to bypass it.”

**Revisit if:** The runtime can suspend Engineer during nested work and require TechLead review before integration.

## Consequences

Boilerplate now requires a return, a separate assignment and reassignment to Engineer. Permissions enforce targets but cannot guarantee ordering; offline checks cannot prove live behavior (implementation_plan.md:15–18,26–28,39).

## Evidence (path:line / commit / quote)

34f159b; approved_spec.md:8–15; implementation_plan.md:43.
