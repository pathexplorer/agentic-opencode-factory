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

1. Start every session: `oc-env-check`
2. Before implementation: `oc-bootstrap`
3. After code changes: `oc-fix && oc-lint`
4. Before completion: `oc-precommit && oc-test`

# Safety

- NEVER use `rm -rf` or forced recursive deletion. Use `mv` to a trash directory if cleanup is needed.

# Agent Execution Rules

1. **Concise**: Do not re-print plans. Acknowledge briefly (1-2 sentences) and act.
2. **Direct**: Prefer tool execution over meta-commentary.

# Autonomous Workflow (Feature-Driven Development — Hub-and-Spoke)

TechLead acts as the primary Orchestrator responsible for managing the execution lifecycle and invoking sub-agents sequentially. Sub-agents do NOT delegate to each other directly; they always return execution control back to **@TechLead** upon task completion.

When running in autonomous mode, follow this sequential chain:

1. **Phase 0: TechLead (Requirement & Feasibility Gate)**
   - MUST ask clarifying questions FIRST — understand the real goal before proposing anything.
   - MUST challenge the approach — if user's proposed solution is wrong or high-risk, say so and explain why.
   - MUST run Technical Feasibility Gate (verify reference implementations, hidden assumptions, and Plan B fallback).
   - MUST verify information via web search — docs, best practices, current state of tools, reference implementations.
   - MUST wait for user response — do not proceed until user confirms the approach.
   - Produce `approved_spec.md` (requirements, tech stack with justification, feasibility status/risks, fallback plan, constraints).
   - Invoke **@Architect** with `approved_spec.md` as input.
   - NEVER write or modify code files — TechLead's job is to think, not to implement.

2. **Phase 1: Architect**
   - Read `approved_spec.md`, produce `implementation_plan.md`.
   - Return control back to **@TechLead**.

3. **Phase 2: Engineer (via TechLead)**
   - **@TechLead** receives `implementation_plan.md` and invokes **@Engineer**.
   - **@Engineer** reads `implementation_plan.md` and implements core modules.
   - If boilerplate/schemas are needed, **@Engineer** requests **@TechLead** to invoke **@Utility Engineer** (or invokes directly if sub-agent capability is enabled).
   - Before completing implementation, **@Engineer** runs `oc-fix && oc-lint`.
   - Return control back to **@TechLead**.

4. **Phase 3: Utility Engineer (Helper)**
   - Generate schemas, wrappers, helpers on demand.
   - Run `oc-fix` on generated files.
   - Return control back to **@Engineer** (or **@TechLead**).

5. **Phase 4: QA & Escalation Loop (via TechLead)**
   - **@TechLead** invokes **@QA**.
   - **@QA** runs `oc-bootstrap` if needed.
   - **@QA** writes/updates tests, runs `oc-precommit && oc-test`.
   - **If tests fail:** **@QA** returns error logs to **@TechLead**. **@TechLead** re-invokes **@Engineer** with error logs (max 3 retry cycles).
   - **If tests still fail after 3 retries:** **@TechLead** stops the loop to revise the design — it may be fundamentally flawed.
   - **If all pass:** **@QA** reports success to **@TechLead**.

6. **Phase 5: Completion**
   - **@TechLead** verifies all gates pass and completes the session.

**Stop Rule**: End when `oc-precommit` exits 0 and `oc-test` exits 0, or after 3 QA→Engineer retries managed by **@TechLead** (triggers design re-evaluation), or on unrecoverable error.






