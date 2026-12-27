---
name: invariant-audit
description: Audit an implementation or design by tracing what runs, what it touches, and what happens when an engineering guarantee fails.
---

# Invariant audit

Start with the guarantee under review and the boundary that matters. Use the
confirmed scope, existing code and tests, or the proposed design. Inspect only
the relevant paths; mark missing runtime evidence instead of inferring it from
documentation.

| Invariant | What to verify |
|---|---|
| Validation scope | Compare the exact artifact, inputs and environment that passed validation with the artifact selected for delivery. |
| Information disclosure | Trace what reaches stdout, stderr, exceptions, logs and reports when a check denies or fails. Use synthetic values for tests. |
| Mutation scope | Compare the assigned resources with all write targets, including implicit defaults and secondary outputs. |
| Runtime consistency | Follow the launch path to the executable, configuration and artifact actually loaded. Compare these with the reviewed inputs. |
| Authority boundaries | Identify the actor and effective permissions at each entry point. Check where restrictions are enforced and whether other normal entry points share them. |
| Failure propagation | Trace missing prerequisites, nonzero exits and interruptions through callers to the visible result. |
| State transitions | Check which operation changes state, what happens on retry, and what evidence distinguishes a checkpoint or intermediate result from delivery. |
| Independent acceptance | Identify who defines acceptance, implements the change, validates it and authorizes publication. Verify the evidence required at each handoff. |

For each applicable invariant:

1. State the declared guarantee and trace the actual entry point through decision,
   validation, side effects and reported result. Name the relevant resources read
   and modified, including on failure. For a design, trace the proposed path and
   identify what still needs implementation or verification.
2. Try to falsify the guarantee with the smallest applicable counterexample.
   Prefer source inspection and existing tests. Where execution is permitted,
   use disposable fixtures and synthetic data; respect the current role's
   permissions. Never open or echo real credentials or mutate live resources.
3. Record the guarantee, execution path, read/write scope, failure behavior,
   counterexample and evidence (`path:line`, test result, or observed runtime
   fact). Use **PASS** for a guarantee verified within the stated scope,
   **FAIL** for a supported counterexample, or **UNVERIFIED** for missing
   evidence. State the scope of any unverified claim or design assumption.
4. Prioritize supported failures by consequence. Recommend the smallest useful
   correction and a regression check that would fail on the old behavior.
   Separate deterministic checks from decisions that still require judgment.
