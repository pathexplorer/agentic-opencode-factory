---
id: D-0014
title: Enforce planning-role edits and shell access with explicit allowlists
date: 2026-12-27
status: accepted
session: ses_d47bff83fffeO9OY9s2utRjHU3
supersedes: none
superseded_by: none
scope: [agents/TechLead.md, agents/Architect.md, fabric_tests/test_delegation.py]
revisit_if: "A supported OpenCode version changes command matching or a valid planning handoff cannot use the exact allowed commands."
---

## Context

Planning roles must inspect Git and advance their own workflow phases without taking over source edits from implementation roles (transcript: “enforce TechLead and Architect’s edit limits while preserving their Git review and phase handoffs”).

## Decision

Deny edits and shell commands by default for both planning roles. TechLead may edit the spec and implementation plan; Architect may edit only the plan. Allow only the exact shell commands each role needs, called separately (`d537e2f`, `719c028`).

## Alternatives

### Leave the source-write prohibition to role instructions

**Rejected because:** The stage required enforcing the existing planning boundary under `--auto`, not just asking the model to observe it. The offline permission check demonstrated that the intended actions can succeed while source writes and shell redirection are denied.

**Revisit if:** A tool-layer policy can enforce and test the same boundaries centrally without duplicating per-role rules.

### Bundle phase commands into one shell call

**Rejected because:** The first live rehearsal denied Architect's bundled call instead of treating it as individual allowlisted actions.

**Revisit if:** Supported command matching can prove that each command in a bundle is independently authorized and the offline probe verifies it.

## Consequences

Planning actions need explicit entries when their command forms change. Read-only inspection uses the allowed Git commands and dedicated read tools; role instructions specify exact invocations (`agents/TechLead.md:64–82`, `719c028`).

## Evidence (path:line / commit / quote)

- `d537e2f`, `719c028`; `agents/TechLead.md:21–53`.
- Transcript: “OpenCode 2.6.7 enforced both roles’ limits in a network-disabled Podman test, even under `--auto`.”
- Transcript: “Architect bundled its phase commands into a denied shell call.”
