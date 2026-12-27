---
id: D-0009
title: Pin DeepSeek V4.1 Flash 1214 instead of the OpenRouter alias
date: 2026-12-27
status: accepted
session: ses_d496a76d4ffeLfhFsxzqVC3CBS
supersedes: none
superseded_by: none
scope: [opencode.jsonc, profiles/openrouter.jsonc, fabric_tests/test_launcher.py]
revisit_if: "OpenRouter withdraws 1214 or the alias matches or beats its input and output rates."
---

## Context

The user wanted the lower-priced model before the live factory run: “треба Deepseek V4.1 Flash 1214, бо вона зараз значно дешевша”.

## Decision

Select `deepseek/deepseek-v4.1-flash-1214` through OpenRouter in both factory configurations and check the selection in launcher tests (d351068).

## Alternatives

### Keep the unversioned Flash alias

**Rejected because:** At the session’s quoted rates, the alias cost $0.05 per million input tokens and $0.24 per million output tokens, compared with $0.02 and $0.10 for 1214.

**Revisit if:** OpenRouter removes 1214 or the alias becomes equally cheap or cheaper for both token types.

## Consequences

Changing the pin requires updating both configurations and their launcher expectations together (d351068). Stage 9 verified the selected version on the Fast-Track route only.

## Evidence (path:line / commit / quote)

- d351068 — model pin, launcher tests and documentation.
- Session pricing check: “$0.02 per million input tokens and $0.10 per million output tokens, down from $0.05 and $0.24 for the alias.”
- “The live run used Flash 1214.”
