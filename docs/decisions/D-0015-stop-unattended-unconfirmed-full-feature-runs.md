---
id: D-0015
title: Stop unattended full-feature runs at unconfirmed intake or verdict
date: 2026-12-27
status: accepted
session: ses_d47bff83fffeO9OY9s2utRjHU3
supersedes: none
superseded_by: none
scope: [AGENTS.md, agents/TechLead.md, README.MD]
revisit_if: "The factory adds an explicit authorization mechanism that records both approvals for the current full-feature scope."
---

## Context

The workflow requires scope confirmation at intake and after the feasibility verdict, but `run --auto` can approve tool use without obtaining a user decision about the work (`d537e2f`, `README.MD:116–126`).

## Decision

End an unattended full-feature turn with intake questions or the proposed verdict when that gate lacks user confirmation. Tool approval is not scope approval; continue only when the user explicitly confirms the current gate and scope (`d537e2f`, `agents/TechLead.md:118–121`).

## Alternatives

### Treat unattended tool approval as scope confirmation

**Rejected because:** `--auto` answers the permission prompt, not the intake or verdict questions. Proceeding would bypass the user's scope decision (`AGENTS.md`, `d537e2f`).

**Revisit if:** The launch interface supplies a separately recorded user confirmation tied to both gates and the exact scope.

## Consequences

Unconfirmed runs require another user turn with the task context and explicit confirmation. The live rehearsal demonstrated both stops and resumed the full-feature route after approval (`README.MD:124–126`; transcript live Stage 10A acceptance).

## Evidence (path:line / commit / quote)

- `d537e2f`, `719c028`; `README.MD:116–126`.
- Transcript: “Unattended runs paused for intake and verdict confirmation. After approval, Architect, Engineer, Utility Engineer, and QA completed the full workflow.”
