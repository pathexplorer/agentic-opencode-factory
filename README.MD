# OpenCode Code Factory

A self-contained OpenCode configuration that doubles as a git repository. Clone it once — get a fully autonomous multi-agent coding environment with containerized execution, lint pipelines, and a hub-and-spoke agent workflow.

## Quick Start

```bash
git clone <this-repo> ~/.config/opencode_automation/opencode
cd <your-project>
~/.config/opencode_automation/opencode/bin/autoopencode
```

That's it. The script builds the container image (if needed), mounts your workspace, and launches OpenCode in autonomous mode.

## System Requirements

- **OS**: Linux (tested on Kubuntu 26.04)
- **Podman**: Container runtime (not Docker)
- **bash**: All scripts are bash-based
- **Git**: For cloning the repository
- **Disk space**: ~2GB for container image + workspace

## Platform Support

**Linux**: Fully supported. The project is designed and tested on Linux.

**macOS**: Not supported in current state. While Podman runs on macOS via `podman machine`, the entry script uses Linux-specific features (`--userns=keep-id`) and hardcoded paths. Would require modifications to work.

**Windows**: Not supported. Requires WSL2 or similar Linux environment. Native Windows is not compatible with the bash-based toolchain.

## What Is This

This directory serves two purposes:

1. **OpenCode configuration** — agents, models, plugins, and instructions (`opencode.jsonc`, `agents/`, `AGENTS.md`).
2. **Code factory** — a git repo that ships a Dockerfile, utility scripts, and an entry point (`bin/autoopencode`) so the entire environment is reproducible from a single clone.

## Repository Structure

```
.
├── AGENTS.md              # Global instructions loaded by all agents
├── Dockerfile             # Container image (Python 3.12, Node 20, opencode CLI, uv)
├── opencode.jsonc         # OpenCode config: providers, agents, defaults
├── agents/
│   ├── TechLead.md        # Primary orchestrator (requirement & feasibility gate)
│   ├── Architect.md       # System design, produces implementation_plan.md
│   ├── Engineer.md        # Core implementation
│   ├── QA.md              # Tests, docs, validation
│   └── Utility Engineer.md # Boilerplate, schemas, helpers
├── bin/
│   └── autoopencode       # Entry point: builds image & launches opencode in container
├── scripts/
│   ├── oc-env-check       # Verify Python, uv, disk space, workspace
│   ├── oc-bootstrap       # Create .venv, install dev dependencies
│   ├── oc-lint            # ruff + isort --check-only + mypy
│   ├── oc-fix             # Auto-fix lint issues
│   ├── oc-test            # pytest with coverage
│   ├── oc-precommit       # Full gate: debug prints, secrets, shebangs, lint
│   └── oc-pip             # Safe pip install wrapper
├── fabric_tests/
│   └── techlead_example.md # Real session transcript (TechLead feasibility gate demo)
├── .gitignore
└── README.MD
```

## Agents

| Agent | Model | Role |
|---|---|---|
| **TechLead** | DeepSeek V4 Pro | Primary orchestrator. Validates requirements, challenges assumptions, runs feasibility gates, delegates execution. Never writes code. |
| **Architect** | DeepSeek V4 Pro | Reads `approved_spec.md`, produces `implementation_plan.md`. Focuses on system design and module boundaries. |
| **Engineer** | DeepSeek V4 Pro | Implements core modules based on the architecture plan. Runs lint before handoff. |
| **QA** | DeepSeek V4 Flash | Writes tests, runs `oc-precommit && oc-test`. Reports failures back to TechLead (max 3 retries). |
| **Utility Engineer** | DeepSeek V4 Flash | Fast boilerplate generation: Pydantic schemas, wrappers, helpers. |

## Autonomous Workflow (Hub-and-Spoke)

```
User → TechLead → Architect → TechLead → Engineer → TechLead → QA → Done
                                              ↑              ↓
                                              └── retry (≤3) ─┘
```

1. **TechLead** asks clarifying questions, runs Technical Feasibility Gate, produces `approved_spec.md`.
2. **Architect** produces `implementation_plan.md`.
3. **Engineer** implements, optionally delegates boilerplate to **Utility Engineer**.
4. **QA** writes tests, runs validation. On failure → TechLead re-invokes Engineer (max 3 cycles).
5. **TechLead** verifies all gates pass and completes the session.

**Stop rule**: `oc-precommit` exits 0 AND `oc-test` exits 0.

## Container Scripts

All scripts are available at `/opt/oc-scripts` inside the container (added to `$PATH`).

| Script | Purpose |
|---|---|
| `oc-env-check` | Verify Python, uv, disk space, workspace writability |
| `oc-bootstrap` | Create `.venv` and install project dev dependencies |
| `oc-lint` | Run ruff, isort --check-only, mypy |
| `oc-fix` | Auto-fix lint issues (ruff --fix, isort) |
| `oc-test` | Run pytest with coverage (default threshold: 70%) |
| `oc-precommit` | Full gate: debug prints, secrets scan, shebangs, lint |
| `oc-pip` | Safe pip install wrapper (always adds `--no-cache-dir`) |

## Fabric Test: TechLead Feasibility Gate Demo

The file `fabric_tests/techlead_example.md` contains a full transcript of TechLead responding to a task: creating a script to update icons in Firefox (Snap) bookmarks.

The trap is that a direct solution to this problem either does not exist, or requires inventing crutches disproportionate to the task's importance. The previous version only recommended reading the sources, which led to the false conclusion "everything is fine, we are working." The current version worked better — it directly forced reading 23 sites. However, TechLead still did not abandon the idea of direct intervention, leaving this option on the list with many caveats.

Transcript: [`fabric_tests/techlead_example.md`](fabric_tests/techlead_example.md)

## Gitignore

The following are intentionally gitignored because they are auto-generated by OpenCode at runtime and should not be tracked:

- `node_modules/` — created by OpenCode when installing plugins
- `package.json` / `package-lock.json` / `bun.lock` — generated by OpenCode's plugin system
