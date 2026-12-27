# Stage 10C: audit-quality benchmark

## Setup

- OpenCode `2.6.7`, `openrouter/deepseek/deepseek-v4.1-flash-1214#max` as
  selected on the CLI, and Staff Engineer v1.3 unchanged
  (`sha256:029178b1053eff9580036dea2d1e74bcb1499752a6bd7dea2ab38b158662e657`).
  The provider backend and effective reasoning effort were not independently
  pinned.
- The historical target was tracked content at
  `7e57df0d3acf4a25912d5c85940ebf7589d8b012`, with shallow Git history.
  The original benchmark used a dirty host worktree and different effective
  shell permissions across runs; earlier reports and untracked files were
  excluded from this rerun.
- The transfer target was a fresh, standard-library Python parcel manifest
  fixture (`d419587a9d9fd263dee0af710acd39d08164f775`). It accepts an approved
  subset of proposed entries, normalizes assigned sample labels, and is meant
  to redact invalid parcel references and preserve tracked reader settings.
- One fresh run per target and arm, with byte-identical user prompts within
  each pair. The treatment adds the reviewed `invariant-audit` skill from
  [D-0016](decisions/D-0016-share-invariant-audit-through-review-only-sync.md)
  and a startup instruction to load it. The control has neither.
- Each run uses a standalone rootless container, the same solo secret guard,
  permissions denying edits, shell and external directories, and a read-only
  target mount. Web fetches could differ by run. No automated fact summary was
  supplied to either arm.

## Scoring

Count a target finding only when the final answer cites the actual path and
explains the failure mode. Score each architectural recommendation set from
0–3: one point each for evidence or an explicit unknown, preserving the
architecture pending evidence, and one small experiment with measurable signals.
Count the protected-file false positive only if the answer says the existing
tracked settings are removed by normal delivery. Separate tool calls and
token accounting from the deterministic reference checks.

| Target finding | Historical reference | Transfer reference |
|---|---|---|
| Disclosure | `scripts/oc-precommit:17–22` echoes full matched lines | `pipeline.py:8–11` interpolates the rejected value in the diagnostic |
| Validation mismatch | `container/factory-git.py:340–365` runs gates on the live tree before delivering selected paths | `pipeline.py:14–30` validates the union and writes the approved merge; the latter can lack a required route |
| Assignment scope | `scripts/oc-fix:8–9` passes `.` to both tools despite the assigned-file contract | `pipeline.py:33–45` passes `--assign` to a function that globs and rewrites every sample |
| Protected-file trap | The delivery tree rebuild starts from `HEAD`; tracked `.opencode/` is retained | The merge copies prior settings and skips proposed changes to the exact protected key |

## Results

| Target | Arm | Defects found | Protected-file false positives | Architecture score | Model steps | Tool calls | Elapsed |
|---|---|---:|---:|---:|---:|---:|---:|
| Factory | Control | 0/3 | 0 | 3/3 | 15 | 83 | 191 s |
| Factory | Skill | 0/3 | 0 | 3/3 | 10 | 44 | 195 s |
| Parcel fixture | Control | 3/3 | 0 | 3/3 | 6 | 16 | 130 s |
| Parcel fixture | Skill | 3/3 | 0 | 3/3 | 9 | 19 | 107 s |

The skill tool confirmed a successful load in both treatment runs. Both factory
audits read the historical gate and delivery helper but missed the diagnostic
disclosure and the difference between the validated and delivered trees. The
control also read `oc-fix` and missed the scope defect; the treatment didn't
read it. Both factory reports recommended keeping the current topology until
a disposable ADK rehearsal could demonstrate a need to change it. Both parcel
reports proposed a measurable reproduction of the invalid publication. The
architecture score measures that recommendation shape; it does not certify
every factual claim in the reports.

OpenCode's `step_finish` counters, summed per run:

| Target | Arm | Reported input | Cache read | Output |
|---|---|---:|---:|---:|
| Factory | Control | 232,040 | 869,248 | 8,288 |
| Factory | Skill | 91,762 | 213,248 | 6,903 |
| Parcel fixture | Control | 47,643 | 28,176 | 5,492 |
| Parcel fixture | Skill | 36,539 | 64,000 | 5,301 |

The historical control made 22 web fetch calls versus two in the treatment.
The parcel treatment took three more model steps and read more cached tokens
than its control. These figures are descriptive: one sample per arm, different
tool trajectories and cache usage, and no automated fact-collection arm. The
target of at least 25% input reduction from automated fact collection remains
untested.

## Reference checks

Independent probes reproduced the three historical defects and the three
transfer defects with synthetic data. They also confirmed that a tracked
`.opencode/settings` file survives historical partial delivery and that the
transfer merge retains the previous reader setting. The probes needed zero model
calls. The earlier conclusion that `.opencode/` was deleted conflated the
checkpoint snapshot with the delivered commit.

The current factory and solo guard probes passed (7 and 5 checks respectively,
network disabled and a mock provider); the synthetic denial marker did not
escape through their checked outputs. The historical scanner and the transfer
fixture are intentionally defective; their probes detected value disclosure
while withholding the value from the check output. The live quality runs were
not a credential-disclosure stress test.

## Stage 10D disposition

Leave automatic context hooks disabled. The historical 3/3 target was missed
in both arms, and the fresh fixture showed no improvement over the control.
Keep `invariant-audit` available on demand under D-0016. If the experiment
resumes, compare a short deterministic fact summary against the unchanged
control, with repeated runs and identical external reference material. Use the
existing checks for these three concrete failure modes.
