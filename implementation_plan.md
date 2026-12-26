# Stage 7: factory delegation

1. Make `AGENTS.md` the shared sequence. TechLead checks status and live Git
   state, assigns one child at a time, waits for its explicit result, then
   reviews it before dispatching again. Stop for manual review on missing,
   conflicting or ambiguous results, invalid progress, HEAD drift or pending
   publication. Preserve read-only behavior and existing checkpoint rules.
2. In `agents/TechLead.md`, keep primary mode and order `permissions.subagent`
   rules: deny `*`, then allow only `Architect`, `Engineer`, `Utility Engineer`
   and `QA`. In the four child files keep subagent mode, deny all subagent
   launches and require every success, blocker or request to return to TechLead.
3. Keep intake and confirmation gates. NO-GO stops before writing a spec.
   Approved features go through spec → Architect (design, initial plan) →
   Engineer (implementation) → QA. Fast-Track starts with a scoped Engineer
   assignment and proceeds to QA. For boilerplate, Engineer pauses and returns
   requirements; TechLead assigns Utility Engineer, reviews its files and
   `oc-fix` result, then reassigns Engineer to integrate and run `oc-fix` and
   `oc-lint`. Keep this within `implementation`.
4. QA owns tests and `finish` with reviewed literal files. On precommit or
   test failure return a concise diagnosis. TechLead updates the plan and any
   affected spec (Fast-Track: update the scoped instructions) before assigning
   fixes and repeating QA. Allow three retries after the initial attempt.
   Escalate exhausted retries, Git/helper errors or uncertain publication;
   never replay a commit. Require successful `finish` and `delivered` matching
   live HEAD before reporting checkpoint, branch, commit and remaining changes.
5. Align `README.MD` with both routes, helper handoff and stop conditions.
   Explain that permissions limit targets; sequencing relies on instructions.
   Leave profiles, providers, helper code and phase names unchanged.

## Offline verification

Add `fabric_tests/test_delegation.py` using `unittest`. Check ordered rules,
exact role names including spaces, unknown-target denial and all child returns.
Check workflow text for both routes, NO-GO, optional helper round trip, retry
limits and delivery criteria; reject stale direct delegation. Trace missing
handoffs, failed gates, passed gates with pending publication and already
delivered HEAD to ensure no duplicate launch or commit is instructed. Run
`python3 -m unittest discover -s fabric_tests` including existing helper tests.
Static checks cannot guarantee model behavior.

## Review

OpenCode v2.6.7 loaded the expected ordered rules for both profiles offline.
Review found two remaining ambiguities: TechLead labels intake as phases 1–3
while the shared workflow assigns phase 1 to Architect, and Engineer assumes
a plan exists during discrepancy handling. Use unnumbered intake headings,
scope the feasibility requirement to full features and infrastructure, and
refer to scoped instructions on Fast-Track. Preserve the verified permissions.
