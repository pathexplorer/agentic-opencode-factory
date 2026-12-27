---
id: D-0018
title: Require a real offline ADK run for Astra
date: 2026-12-27
status: accepted
session: ses_d46f246f0ffeDj9Pa3FcCmUWgI
supersedes: none
superseded_by: none
scope: [Stage 11 Astra, ADK adapter, schema diff]
revisit_if: "The pinned ADK runtime cannot pass offline factory QA, or the exercise no longer needs to demonstrate ADK delivery."
---

## Context

Stage 11 needed to show that the factory could deliver an ADK application, not just compare schemas. The application and tests had to run without networking, credentials, or cloud services (Astra `approved_spec.md:3–22`).

## Decision

Pin `google-adk==2.17.1`. Compute the schema diff in pure Python, run the result through a fresh `InMemoryRunner` session with a deterministic `BaseLlm`, and return canonical JSON only if ADK's response matches the computed report. Treat missing, invalid, or mismatching ADK output as an error rather than emitting the direct diff (Astra `approved_spec.md:29–32`, `astra_agent/agent.py:38–84,97–124`).

## Alternatives

### Ship the stdlib-only schema-diff CLI

**Rejected because:** It would be deterministic and offline, but would not exercise ADK. The approved spec kept it only as a plan B and explicitly excluded it from counting as ADK validation (Astra `approved_spec.md:50–52,71–73`).

**Revisit if:** The pinned ADK version cannot pass local offline QA and the project accepts a schema-diff utility without claiming ADK validation (Astra `approved_spec.md:57–64,71–73`).

### Return the local diff if ADK fails

**Rejected because:** A successful report would hide the failure of the runner that Stage 11 is meant to exercise (Astra `implementation_plan.md:146–148,174–180`).

**Revisit if:** The CLI is explicitly repurposed as a standalone schema-diff utility and its acceptance checks no longer require a successful ADK run (Astra `approved_spec.md:50–52,71–73`).

## Consequences

The pure rule engine remains separate from ADK, but successful CLI execution depends on the pinned runtime and matching output. This retains ADK's transitive dependencies and exposes runner failures instead of returning a partial report (Astra `approved_spec.md:43–48,57–64`, `implementation_plan.md:15–26,140–149`).

## Evidence (path:line / commit / quote)

- `~/Factory/projects/stage11-astra/approved_spec.md:10–22,29–32,50–52,71–73` — offline scope, chosen stack, and stdlib fallback limits.
- `~/Factory/projects/stage11-astra/astra_agent/agent.py:38–84,97–124` — runner invocation and output check, delivered in Astra commit `90480b8c8588710b8cf2257af2c81818a71a0ac8`.
