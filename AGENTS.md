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

# Autonomous Workflow (Feature-Driven Development)

When running in autonomous mode, follow this sequential chain:

1. **Phase 0: TechLead**
   - Interactive discovery with user, challenge unnecessary dependencies, verify API feasibility.
   - Produce `approved_spec.md` (requirements, tech stack, constraints).
   - Delegate to **@Architect** with `approved_spec.md` as input.

2. **Phase 1: Architect**
   - Read `approved_spec.md`, produce `implementation_plan.md`.
   - Delegate to **@Engineer**.

3. **Phase 2: Engineer**
   - Read `implementation_plan.md`, implement core modules.
   - Offload boilerplate/schemas to **@Utility Engineer** as needed.
   - Before handoff, run `oc-fix && oc-lint`.
   - Delegate to **@QA**.

4. **Phase 3: Utility Engineer**
   - Generate schemas, wrappers, helpers on demand.
   - Run `oc-fix` on generated files.
   - Return control to **@Engineer**.

5. **Phase 4: QA**
   - Run `oc-bootstrap` if needed.
   - Write/update tests, run `oc-precommit && oc-test`.
   - If tests fail: report to **@Engineer** with error logs (max 3 retry cycles).
   - If all pass: session complete.

**Stop Rule**: End when `oc-precommit` exits 0 and `oc-test` exits 0, or after 3 QA→Engineer retries, or on unrecoverable error.
