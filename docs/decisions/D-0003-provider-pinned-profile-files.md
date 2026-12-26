---
id: D-0003
title: Pin provider and model through selectable profile files instead of a switching script
date: 2026-12-26
status: accepted
session: ses_d4e0cb92fffe5yDFo2Iau3wRDD
supersedes: none
superseded_by: none
scope: [profiles/openrouter.jsonc, profiles/openai.jsonc, bin/autoopencode, opencode.jsonc]
revisit_if: "A single profile must fall back automatically between OpenRouter and OpenAI or model IDs change per provider"
---

## Context

The user uses OpenRouter (DeepSeek) and an OpenAI subscription as two separate sources and
asked whether to script switching between them. The regular profile could silently fall back
across providers, and the older factory config had no provider restriction.

## Decision

Provide two explicit container-only profiles selected with `autoopencode --profile openrouter|openai`.
Each profile pins one model and adds provider-use policies allowing only that provider.
The launcher validates that profile policy and model prefix before launching.

## Alternatives

### One shared configuration with multiple providers and a switching shell script

**Rejected because:** the user's suggestion of a switching script was replaced by native CLI
profile selection; a single config with multiple providers could silently fall back to a
different provider, changing cost and behavior.

**Revisit if:** profile files diverge so much that duplication becomes error-prone.

### Allow all providers in each profile and let the model name choose

**Rejected because:** provider policies deny `provider.use` for `*` and allow only the chosen
provider, so a missing model never reroutes to another provider.

**Revisit if:** OpenCode adds a verified model allowlist without provider policies.

## Consequences

Default `openrouter` profile uses `openrouter/deepseek/deepseek-v4.1-flash` (README.MD:337-338);
`--profile openai` uses `openai/gpt-6.3-astra` (`profiles/openai.jsonc:3`). Both profiles
disable update checks and cap tool output (`profiles/openrouter.jsonc:6-7`).

## Evidence (path:line / commit / quote)

- `profiles/openrouter.jsonc:3-11` and `profiles/openai.jsonc:3-11` set model and single-provider policies.
- `bin/autoopencode:15-20` parses `--profile`; `bin/autoopencode:87-97` rejects any profile that does not allow exactly its provider.
- Transcript: "Може написати баш скрипт, який 'перемикає' моделі з openrouter/deepseek на openai" (user) and README.MD:337-338.
