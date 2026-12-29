---
id: D-0021
title: Keep standalone cloud deployments interactive and verify private settings by metadata
date: 2026-12-29
status: accepted
session: ses_d4646ef25ffeQRoV5lCnajWsQL
supersedes: none
superseded_by: none
scope: [standalone agents/cloud-engineer.md, standalone tests/offline-permissions.mjs]
revisit_if: "OpenCode can require human consent for a specific deployment even under automatic tool approval."
---

## Context

Cloud Engineer needed to run deployment scripts and verify configuration. Its earlier instructions called for inspecting live secrets during verification. The user approved reviewing unrestricted shell access as part of the standalone update.

## Decision

Ask before running shell commands except for `gcloud version`, `podman --version` and `docker --version`. Deny direct gcloud token printing, secret version access and delegation. Require a dry run and explicit confirmation for provisioning, deletion or replacement. Compare resource names, version metadata and public configuration. For private fields use a verifier that returns field names and pass/fail only.

## Alternatives

### Leave shell access open and rely on confirmation instructions

**Rejected because:** The same agent can check a version or change a deployment. Interactive prompts let the operator check the actual command and environment before a change.

**Revisit if:** All mutating operations pass through a deployment service that independently checks human approval for the specific change.

### Print live values to compare with the manifest

**Rejected because:** Tool output would expose private values to the session. Metadata and a separate comparison result support verification without returning the values.

**Revisit if:** A required comparison cannot be made from metadata and no private verifier exists. Review the verifier design before extending access.

## Consequences

Use interactive sessions for deployments. `--auto` accepts `ask` decisions, so it cannot establish human consent. Report any fields the verifier could not check. The offline checks exercised permission decisions only.

## Evidence (path:line / commit / quote)

- [Standalone commit d6b733c](https://github.com/pathexplorer/opencode-configuration/commit/d6b733cced806be3545d9c9111fed70cd4ded1a7): `agents/cloud-engineer.md:5–29,51–56,74–85`, `plugins/secret-guard.md:45–48`, `tests/offline-permissions.mjs:71–77`.
- Transcript: “Cloud Engineer's approval prompts are automatically accepted under `--auto`. Use interactive mode for deployments.”
