---
id: D-0019
title: Combine global V2 denials with Secret Guard in standalone OpenCode
date: 2026-12-29
status: accepted
session: ses_d4646ef25ffeQRoV5lCnajWsQL
supersedes: none
superseded_by: none
scope: [standalone opencode.jsonc, standalone plugins/secret-guard.ts]
revisit_if: "Native OpenCode checks cover resolved paths, patch destinations and sensitive content in the offline fixtures."
---

## Context

The user approved six targeted updates to the interactive installation. Standalone agents need different tools, but opening credential files and common recursive deletion commands should stay blocked across roles. The factory has its own profiles and template rules under D-0005.

## Decision

Use global V2 `tool.use` policies for common destructive commands and sensitive resources. Run Secret Guard on tool input and permission evaluation to check paths, symlink targets, existing parents of new files, patch destinations and small text reads. Keep regular worktrees and tool outputs usable under the same file checks. Report denial categories without arguments. Keep Podman, autonomous recovery and delivery gates in the factory.

## Alternatives

### Put all restrictions in agent permissions

**Rejected because:** Agent rules are applied after shared permissions. Global policy denials still apply after role rules and saved approvals, and path patterns alone cannot inspect resolved targets or file content.

**Revisit if:** OpenCode supplies a single mandatory check that passes the same permission, symlink, patch and content tests across agents.

### Deny the entire OpenCode data tree

**Rejected because:** OpenCode also uses that tree for ordinary checkouts and tool results. The standalone tests explicitly exercise both locations.

**Revisit if:** OpenCode moves both kinds of user files outside the private store and the supported XDG layouts follow that separation.

## Consequences

Standalone also blocks environment templates. Direct content scanning covers text files up to 256 KiB. Computed paths, indirect searches and arbitrary scripts remain outside the guarantee. Quoted prose needs regression coverage because the guard initially read a word in a commit message as a path.

## Evidence (path:line / commit / quote)

- [Standalone commit d6b733c](https://github.com/pathexplorer/opencode-configuration/commit/d6b733cced806be3545d9c9111fed70cd4ded1a7): `opencode.jsonc:13–65`, `plugins/secret-guard.ts:74–118,123–183,205–215`, `plugins/secret-guard.md:3–36`.
- Standalone `tests/secret-guard.test.mjs:38–100`; [V2 policy order](https://opencode.ai/docs/policies#tools).
