# General Context

- **OS**: Kubuntu 26.04
- **Preferred languages**: Python, Bash
- **Shell**: bash

# Container Utilities

The following scripts are available at `/opt/oc-scripts` (in `$PATH`):

| Script | Purpose |
|---|---|
| `oc-env-check` | Verify Python, uv, disk space, workspace writability |
| `oc-bootstrap` | Create `.venv` and install project dev dependencies |
| `oc-lint` | Run ruff, isort --check-only, mypy |
| `oc-fix [--] FILE ...` | Auto-fix lint issues in explicit project files (Ruff and isort) |
| `oc-test` | Run pytest with coverage (default threshold: 70%, override via `OC_COV_THRESHOLD`) |
| `oc-precommit` | Full gate: debug prints, secrets scan, shebangs, lint |
| `oc-pip` | Safe pip install wrapper (always adds `--no-cache-dir`) |

# Dependency Management (Host-Container Sync)
- **Single Source of Truth**: All new Python packages MUST be declared strictly in `pyproject.toml`.
- **Forbidden Action**: NEVER use `pip install` or `oc-pip` for standalone dependency installation. This breaks host-container environment parity.
- **Syncing Rule**: After modifying `pyproject.toml`, immediately run `oc-bootstrap` to sync the container's `.venv`.

## Workflow

In `/workspace`, first inspect `python3 -I /opt/factory-git.py status`, existing
`approved_spec.md` and `implementation_plan.md`, live HEAD, staged and unstaged
changes and untracked files. Confirm the next action against the current request.
Never resume a shared chat, replay interrupted commands or retry a commit
automatically. Stop for manual review on invalid state, HEAD drift or pending
publication. Keep `.factory/` private and helper-managed. Never save prompts,
credentials, tool output or agent messages there. Leave progress untouched for
read-only requests. Only `finish` may record delivery.

1. Start every session: `oc-env-check`
2. Before implementation, engineering runs `oc-bootstrap`.
3. After code changes, engineering runs `oc-fix -- path/to/assigned.py` from the project root,
   listing only assigned Python files. Skip `oc-fix` if none; run `oc-lint` as usual.
4. Follow the preparation, approval and delivery handoffs below. Never stage
   manually or push.

# Safety

- NEVER use `rm -rf` or forced recursive deletion. Use `mv` to a trash directory if cleanup is needed.

# Agent Execution Rules

1. **Concise**: Do not re-print plans. Acknowledge briefly (1-2 sentences) and act.
2. **Direct**: Prefer tool execution over meta-commentary.

# Autonomous Workflow (Feature-Driven Development — Hub-and-Spoke)

Only TechLead launches subagents. After the status and live Git review above,
assign one child at a time with its scope, inputs and expected result. Wait for
and review its explicit return before dispatching again. Children return every
success, blocker or request to TechLead. Stop for manual review on missing,
conflicting or ambiguous results, invalid progress, HEAD drift, Git/helper
errors or uncertain publication. If this task is already `delivered` at live
HEAD, report it and stop without dispatching or repeating `finish`.

## Routing Modes

- **Fast-Track Maintenance** (lint, warnings, isolated fixes with no architectural impact): skip the spec and Architect. TechLead gives Engineer scoped instructions and starts at implementation, then assigns QA after review.
- **Full Feature / Infrastructure Change**: Follow the sequential chain below.

## Full feature intake and design

1. **Phase 0: TechLead (First Principles & Feasibility Gate)**
   - MUST challenge the "Why" FIRST — verify the real threat, "Do Nothing" baseline, and success criteria before proposing solutions.
   - MUST separate the Goal from the Tool and enforce the **Complexity Cap** (reject chaining 3+ host-level primitives/daemons in favor of a single native/managed primitive).
   - MUST run the **Technical Feasibility Gate** (Gate 1: Reference Implementation, Gate 2: Hidden Assumptions & Complexity, Gate 3: Native Plan B) using web search and assign `VERIFIED` / `LIKELY` / `UNVERIFIED` / `HIGH RISK` statuses.
   - MUST wait for user confirmation on the intake questions and final verdict before proceeding.
   - If confirmation is missing, end the turn with the intake questions or the
     proposed verdict and scope. In `run --auto`, end the run at that point.
     Auto-approving a tool call does not confirm intake or a verdict. Only explicit
     user confirmation for the current scope can satisfy either gate.
   - **Verdict Routing**:
     - **`NO-GO`**: Output the concise verdict in chat and **halt the workflow immediately**. Do NOT create `approved_spec.md` and do NOT invoke `@Architect` or `@Engineer`.
     - **`GO` or `GO WITH CHANGES`**: Produce `approved_spec.md` (restated goal & real threat, scope, justified tech stack, gate results with evidence, ranked risks, Plan B, constraints) and invoke **@Architect**.
   - NEVER write or modify code files — TechLead's job is to think, verify, and orchestrate.

2. **Phase 1: Architect**
   - Read `approved_spec.md` (respecting all gate constraints, ranked risks, and chosen primitives), produce `implementation_plan.md`.
   - Return control back to **@TechLead**.

## Implementation and delivery (both routes)

1. TechLead assigns Engineer the reviewed plan or Fast-Track instructions.
   Engineer pauses on discrepancies and returns planned versus actual behavior.
   TechLead updates the affected instructions before work resumes.
2. For boilerplate, Engineer pauses and returns requirements to TechLead.
   TechLead assigns Utility Engineer, reviews its files and `oc-fix` result,
   then reassigns Engineer to integrate them. Stay in `implementation`.
   Engineer runs `oc-fix` on assigned Python files if any, then runs `oc-lint`
   and returns files and results.
3. After implementation review, TechLead assigns QA preparation. QA records
   `phase qa`, prepares tests, docs and literal `.env.example` templates, and
   returns the complete literal project-relative task paths, including deletions.
   Engineering owns source, docstrings and dependencies, including dependencies
   requested by QA. Stop for manual review on staged changes, mixed edits in a
   task file or conflicts.
4. TechLead inspects the full selected changes, including untracked files, and
   runs `python3 -I /opt/factory-git.py review -- FILE ...`. TechLead authorizes
   that candidate using the reported branch, HEAD and tree:
   `python3 -I /opt/factory-git.py approve --branch REF --head HEAD_OR_UNBORN --tree TREE -- FILE ...`.
   Only TechLead runs `review` and `approve`.
5. TechLead gives QA a separate delivery-only assignment with the approved
   tree ID, identical paths and reviewed commit message. QA runs
   `python3 -I /opt/factory-git.py finish -m MESSAGE -- FILE ...` once, with no
   edits or phase change during the assignment. `finish` runs `oc-precommit`
   and `oc-test` on the approved candidate before committing locally.
6. On `oc-precommit` or `oc-test` failure, QA returns the failing checks,
   category and suspected cause without raw output. TechLead updates
   `implementation_plan.md` and any affected `approved_spec.md` (Fast-Track:
   update scoped instructions) with the diagnosis and required fixes before
   assigning Engineer corrections and repeating QA preparation. Every new
   delivery attempt requires fresh review and approval. Allow at most 3 retries
   after the initial attempt, then stop for design review.
7. QA and TechLead verify successful `finish`, status `delivered` matching
   live HEAD, and `git rev-parse --verify HEAD^{tree}` matching the approved
   tree before reporting checkpoint ref/hash, branch, commit and remaining
   changes. Passed gates alone cannot establish delivery. Never replay a commit.
