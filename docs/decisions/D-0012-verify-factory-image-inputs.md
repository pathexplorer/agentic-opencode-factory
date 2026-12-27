---
id: D-0012
title: Verify factory images against local build inputs and rebuild explicitly
date: 2026-12-27
status: accepted
session: ses_d4824a4e6ffe16QuIdL7SGMylH
supersedes: none
superseded_by: none
scope: [bin/autoopencode, Dockerfile, scripts/, README.MD]
revisit_if: "The factory adopts an externally built image that can verify its provenance against the checkout without a local build."
---

## Context

The delivery helper could be newer than the QA scripts baked into the local image. A disposable rootless Podman test showed that the old `doctor` still passed after a baked script changed (`approved_spec.md:5–9`).

## Decision

Label the image with a fingerprint of the exact archived Dockerfile and `scripts/` inputs plus the requested `OPENCODE_VERSION`. Verify the local label and use the inspected image ID rather than the mutable tag. Require `autoopencode rebuild` for stale and unmarked images; preserve first-build behavior when no image exists and keep `status` offline (`implementation_plan.md:11–29`, `implementation_plan.md:35–79`; `3fe52ae`).

## Alternatives

### Continue checking only whether the tag exists

**Rejected because:** The old `doctor` passed despite local changes to baked scripts, leaving no way to detect a helper/QA mismatch (`approved_spec.md:5–9`).

**Revisit if:** The factory can verify externally built image provenance against the checkout without a local build.

### Rebuild automatically when reuse detects drift

**Rejected because:** An unattended launch should not initiate a rebuild; the explicit command refreshes the image without sign-in or project work (session: “I recommend an explicit rebuild so unattended launches don’t trigger one”; `approved_spec.md:15–21`).

**Revisit if:** Unattended rebuilds become an explicit opt-in with a defined build and failure policy.

## Consequences

Legacy installations need a one-time rebuild. The check detects local input drift, not upstream release changes under `latest`. If the Dockerfile starts copying new context inputs, the archive and fingerprint logic must change together (`implementation_plan.md:19–23`, `implementation_plan.md:81–86`).

## Evidence (path:line / commit / quote)

- `3fe52ae` — stale Podman image detection.
- `implementation_plan.md:115–122` — rootless Podman cases for the label, tar context, image ID, and failed rebuild behavior.
- Session: “I also verified that a failed rebuild leaves the previous tag in place.”
