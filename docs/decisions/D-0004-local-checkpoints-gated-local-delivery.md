---
id: D-0004
title: Checkpoint and deliver locally inside the factory instead of pushing to GitHub
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [container/factory-git.py, bin/autoopencode, profiles/openrouter.jsonc, profiles/openai.jsonc, agents/QA.md]
revisit_if: "Finished factory projects must be published to a remote without host-side action or offline host review becomes infeasible"
---

## Context

The user asked whether container results vanish and whether a final GitHub push is needed for
persistence. The project directory is a host bind mount, so file results survive container
removal. The user then said: "Мабуть для першої автономної фабрики можна пуш прибрати поки
що."

## Decision

Keep results on the host exclusively, add a factory Git helper that creates
`refs/checkpoints/<name>` snapshots and performs gated local delivery through
`factory-git.py finish`. Shell provisioning blocks direct `git push`. Nothing is pushed from
the factory.

## Alternatives

### Final `git push` to GitHub as the delivery step

**Rejected because:** host files are already durable through the bind mount; pushing would add
credentials, network write access and remote side effects to autonomous runs for no
persistence gain, and the user deferred push for the first autonomous factory.

**Revisit if:** a factory run must hand off results across machines without host intervention.

### Rely on editor auto-save or no checkpoints

**Rejected because:** autonomous agents change shared project files immediately; the helper
creates independent recovery refs before work and before gated delivery.

**Revisit if:** the host adds a separate snapshot mechanism outside the container.

## Consequences

QA must run `finish` with literal reviewed paths; it requires a clean index and a local
branch and stops for manual review on mixed edits or failures (`AGENTS.md:40`,
`agents/QA.md:21`). Profiles deny `git push` commands, but network isolation is still not
enforced (`README.MD:219-222`). Recovery guidance for interrupted gates or publications lives
in `README.MD:129-208`.

## Evidence (path:line / commit / quote)

- `container/factory-git.py:340-381` implements gated `finish` and local commit publication.
- `container/factory-git.py:424-443` records phases and checkpoints under `refs/checkpoints/NAME`.
- `profiles/openrouter.jsonc:38-39` denies `git push` shell commands.
- `README.MD:195-208` documents local delivery; transcript quote: "Мабуть для першої автономної фабрики можна пуш прибрати поки що."
