---
id: D-0011
title: Use a fresh environment and enforce the delivery QA filesystem boundary with Landlock
date: 2026-12-27
status: accepted
session: ses_d484e4767ffej1cCOLbzqkF5V0
supersedes: none
superseded_by: none
scope: [container/factory-git.py, scripts/oc-bootstrap, scripts/validation-tools.sh]
revisit_if: "A supported rootless host cannot provide Landlock ABI 3 or later, or a supported deployment offers an equivalent filesystem boundary with fewer constraints."
---

## Context

A fresh venv stops accidental reuse of the live `.venv`, but the session found that an explicitly declared local dependency could still point into `/workspace`. The approved guarantee was to keep live project files out of validation inputs (`implementation_plan.md:26-55`; session report: “it doesn’t stop uv from following that path”).

## Decision

Provision a fresh candidate-specific Python environment in scratch. Apply Landlock ABI 3 or later to dependency setup and both validation gates, deny access to the live workspace, and block delivery if isolation or setup fails. Leave the parent helper outside that restriction so it can publish after QA (`implementation_plan.md:26-55`; `4699fbf`).

## Alternatives

### Trust explicitly declared external dependencies

**Rejected because:** A dependency declared by the candidate could still resolve against unselected live files. The session chose to “preserve the stronger guarantee.”

**Revisit if:** The project explicitly changes its delivery contract to permit and independently verify external inputs.

### Create a nested mount namespace inside the container

**Rejected because:** The session found that “the current rootless container rejects creating a nested mount namespace,” whereas Landlock worked without a second container or a dependency-file parser.

**Revisit if:** The supported rootless runtime permits the nested namespace and QA verifies equivalent isolation without broadening container privileges.

## Consequences

Delivery requires a kernel that can enforce the rules and a fresh environment that can resolve the selected tree’s dependencies under the existing network policy. Live-workspace dependencies, unavailable offline dependencies, and isolation setup failures block publication (`implementation_plan.md:38-55`, `implementation_plan.md:63-66`; `4699fbf`).

## Evidence (path:line / commit / quote)

- `4699fbf`; `container/factory-git.py:488`, `fabric_tests/test_factory_git.py:417`, `fabric_tests/test_factory_git.py:428`, `fabric_tests/test_factory_git.py:440`.
- Rootless Podman report: “Dependencies under `/workspace` and unavailable offline dependencies also blocked delivery without changing HEAD or the index.”
