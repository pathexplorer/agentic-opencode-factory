---
id: D-0005
title: Layer secret protection and stricter tool output limits across factory profiles and skills
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [container/plugins/secret-guard, profiles/openrouter.jsonc, profiles/openai.jsonc, container/skills/bash-context-guard, AGENTS.md]
revisit_if: "OpenCode itself provides filesystem-level secret isolation and tool output caps that make plugin and permission layers redundant"
---

## Context

The regular personal configuration blocked credential paths and had a context guard skill;
the factory had permission entries only for some commands and tool output limits an order of
magnitude larger (README.MD:219-229; transcript comparison 50,000 vs 1,000,000 bytes). The
factory runs autonomous agents inside one container with shared credentials.

## Decision

Layer defenses: the `secret-guard` plugin hooks tool execution and permissions, profiles deny
read/shell access to credential paths, tool output is capped at 51,200 bytes / 2,000 lines,
and `bash-context-guard` plus `AGENTS.md` guidance bound shell output. Shell network access
remains a documented residual risk.

## Alternatives

### Rely only on config permission rules

**Rejected because:** config path globs do not inspect shell literals or detect credential
signatures inside read files; the plugin adds hook-level blocking before tools run.

**Revisit if:** OpenCode gains native execution-time content scanning without plugins.

### Keep the old high tool output limit

**Rejected because:** multiple agents inspect logs and run tests; the transcript notes the old
factory allowed roughly 20x more output per tool result, risking context exhaustion.

**Revisit if:** work requires large outputs and a dedicated paging tool replaces raw limits.

## Consequences

False positives may block legitimate reads of files carrying secret-like names; `.env.example`
is allowed with placeholder patterns (`profiles/openrouter.jsonc:13-16`,
`container/plugins/secret-guard/index.js:34-38`). Code can still execute arbitrary shell
commands and access the network; the README states this plainly (`README.MD:219-233`).

## Evidence (path:line / commit / quote)

- `container/plugins/secret-guard/index.js:19-92` implements signatures, assignment matching and hooks.
- `profiles/openrouter.jsonc:6,12-39` sets tool output cap and credential/push denies.
- `container/skills/bash-context-guard/SKILL.md:1-34` documents timeouts and byte caps.
- `AGENTS.md:42-44` records the no-recursive-delete safety rule.
- Transcript: earlier factory "permits 20 times more output by bytes per tool result."
