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
| `oc-fix` | Auto-fix lint issues (ruff --fix, isort) |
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
2. Before implementation: `oc-bootstrap`
3. After code changes: `oc-fix && oc-lint`
4. Before completion in `/workspace`, QA uses `python3 -I /opt/factory-git.py finish -m "type: description" -- path/to/file ...` with reviewed literal task files. It checkpoints and runs `oc-precommit` then `oc-test` before a local commit. Never stage manually or push.

# Safety

- NEVER use `rm -rf` or forced recursive deletion. Use `mv` to a trash directory if cleanup is needed.

# Agent Execution Rules

1. **Concise**: Do not re-print plans. Acknowledge briefly (1-2 sentences) and act.
2. **Direct**: Prefer tool execution over meta-commentary.

# Autonomous Workflow (Feature-Driven Development — Hub-and-Spoke)

TechLead acts as the primary Orchestrator responsible for validating requirements from first principles, managing the execution lifecycle, and invoking sub-agents sequentially. Sub-agents do NOT delegate to each other directly; they always return execution control back to **@TechLead** upon task completion.

## Routing Modes

- **Fast-Track Maintenance** (linting fixes, minor isolated bugfixes, warning cleanup with zero architectural impact): **@TechLead** skips `approved_spec.md` and `@Architect`, invoking **@Engineer** directly, followed by **@QA**.
- **Full Feature / Infrastructure Change**: Follow the sequential chain below.

## Sequential Chain (Full Feature Mode)

1. **Phase 0: TechLead (First Principles & Feasibility Gate)**
   - MUST challenge the "Why" FIRST — verify the real threat, "Do Nothing" baseline, and success criteria before proposing solutions.
   - MUST separate the Goal from the Tool and enforce the **Complexity Cap** (reject chaining 3+ host-level primitives/daemons in favor of a single native/managed primitive).
   - MUST run the **Technical Feasibility Gate** (Gate 1: Reference Implementation, Gate 2: Hidden Assumptions & Complexity, Gate 3: Native Plan B) using web search and assign `VERIFIED` / `LIKELY` / `UNVERIFIED` / `HIGH RISK` statuses.
   - MUST wait for user confirmation on the intake questions and final verdict before proceeding.
   - **Verdict Routing**:
     - **`NO-GO`**: Output the concise verdict in chat and **halt the workflow immediately**. Do NOT create `approved_spec.md` and do NOT invoke `@Architect` or `@Engineer`.
     - **`GO` or `GO WITH CHANGES`**: Produce `approved_spec.md` (restated goal & real threat, scope, justified tech stack, gate results with evidence, ranked risks, Plan B, constraints) and invoke **@Architect**.
   - NEVER write or modify code files — TechLead's job is to think, verify, and orchestrate.

2. **Phase 1: Architect**
   - Read `approved_spec.md` (respecting all gate constraints, ranked risks, and chosen primitives), produce `implementation_plan.md`.
   - Return control back to **@TechLead**.

3. **Phase 2: Engineer (via TechLead)**
   - **@TechLead** receives `implementation_plan.md` and invokes **@Engineer**.
   - **@Engineer** reads `implementation_plan.md` and implements core modules.
   - If boilerplate/schemas are needed, **@Engineer** requests **@TechLead** to invoke **@Utility Engineer** (or invokes directly if sub-agent capability is enabled).
   - Before completing implementation, **@Engineer** runs `oc-fix && oc-lint`.
   - If reality contradicts the plan, **@Engineer** reports EXACT discrepancies (planned vs actual) to **@TechLead** so documents can be updated — never silently improvises.
   - Return control back to **@TechLead**.

4. **Phase 3: Utility Engineer (Helper)**
   - Generate schemas, wrappers, helpers on demand.
   - Run `oc-fix` on generated files.
   - Return control back to **@Engineer** (or **@TechLead**).

5. **Phase 4: QA & Escalation Loop (via TechLead)**
   - **@TechLead** invokes **@QA**.
   - **@QA** runs `oc-bootstrap` if needed.
   - **@QA** writes/updates tests and runs `finish` as above. Stop for manual review on staged changes, mixed edits in a task file, conflicts or Git errors.
   - **If tests fail:** **@QA** returns a structured summary to **@TechLead** (failing tests, failure category, suspected root cause). Never persist raw output.
   - **Document Sync Gate:** Before ANY re-invocation of **@Engineer**, **@TechLead** MUST update `implementation_plan.md` (and `approved_spec.md` if scope changed) with the failure summary, root cause, and required fixes. NEVER re-invoke **@Engineer** with stale documents.
   - **@TechLead** re-invokes **@Engineer** with the updated documents (max 3 retry cycles).
   - **If tests still fail after 3 retries:** **@TechLead** stops the loop to revise the design — it may be fundamentally flawed.
   - **If delivery succeeds:** **@QA** reports checkpoint ref/hash, branch/hash and remaining changes to **@TechLead**.

6. **Phase 5: Completion**
   - **@TechLead** verifies all gates pass and completes the session.

**Stop Rule**: End on `NO-GO` verdict in Phase 0, successful `finish`, after 3 QA→Engineer retries managed by **@TechLead** (triggers design re-evaluation), or on unrecoverable error.




