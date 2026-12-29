---
id: D-0020
title: Give standalone reviewers explicit tool allowlists
date: 2026-12-29
status: accepted
session: ses_d4646ef25ffeQRoV5lCnajWsQL
supersedes: none
superseded_by: none
scope: [standalone agents/TechLead.md, standalone agents/Staff_Engineer.md, standalone tests/offline-permissions.mjs]
revisit_if: "A required review cannot be completed with the current tools, or an OpenCode upgrade changes the observed tool list."
---

## Context

Standalone TechLead evaluates ideas and Staff Engineer reviews existing code. Both work independently. TechLead's specification instructions conflicted with read-only review, and Staff Engineer had broad shell patterns. Factory TechLead has a different assignment under D-0007 and D-0014.

## Decision

Deny all tools by default for both standalone roles. Allow read, glob, grep, skills, questions and the two web research tools. Ask about external directories. TechLead returns verdicts and requested specifications in chat. Staff Engineer can additionally run four exact Git commands for status, recent history and staged or unstaged diff statistics. Check the actual tool list and permission decisions in the offline test.

## Alternatives

### Disable only Code Mode and common write tools

**Rejected because:** The offline run still exposed tools for creating sessions, worktrees and automations. Listing allowed tools also keeps newly introduced capabilities out of the review roles until reviewed.

**Revisit if:** A built-in read-only role passes the same tool enumeration and negative permission checks across supported versions.

### Allow Git and file discovery by command prefix

**Rejected because:** Broad prefixes accept options outside the intended inspection, including writing diff output to a file. Dedicated discovery tools and four fixed commands covered the agreed review.

**Revisit if:** A recurring review requires another inspection and an offline test can distinguish the exact safe invocation from redirection and write options.

## Consequences

Changes to review tools or command forms require a matching test update. Writing a specification to disk or running a build requires a separate role with that assignment.

## Evidence (path:line / commit / quote)

- Transcript: “The offline run showed that disabling Code Mode still exposed tools for creating sessions, worktrees, and automations.”
- [Standalone commit d6b733c](https://github.com/pathexplorer/opencode-configuration/commit/d6b733cced806be3545d9c9111fed70cd4ded1a7): `agents/TechLead.md:5–32,127–129`, `agents/Staff_Engineer.md:5–44,53–57`, `tests/offline-permissions.mjs:22–45,48–70,99–118`.
