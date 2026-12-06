# OpenCode Code Factory

![factory](cover.webp)

A self-contained OpenCode configuration that doubles as a git repository. Clone it once — get a fully autonomous multi-agent coding environment with containerized execution, lint pipelines, and a hub-and-spoke agent workflow.

Everything runs inside a Podman container. No language toolchains, no npm, no pip — just Podman and git on the host.

---

## Architecture Overview

```
Host (Kubuntu 26.04)
└── autoopencode  ──► Podman container (python:3.12-bookworm)
                       ├── opencode binary
                       ├── uv package manager
                       ├── Node.js 20
                       └── /opt/oc-scripts/ (factory utilities)
```

**Base Image**: `python:3.12-bookworm` (full Debian-based image)

**Included tools** (no separate install needed):
- `python3`, `pip`, `uv`
- `gcc`, `make`, `build-essential`, `python3-dev`, `libssl-dev`, `libffi-dev`
- `git`, `curl`, `bash`, coreutils
- `nodejs` 20 + `npm`
- `opencode` CLI (v1.18.4)
- Factory scripts at `/opt/oc-scripts/` (in PATH)

---

## Prerequisites

The container reuses your host's OpenCode data directory (`~/.local/share/opencode`) as the **source of truth for API keys and credentials**.

### Scenario A (Recommended): Install OpenCode on the host

```bash
# Install opencode CLI on the host
curl -fsSL https://opencode.ai/install.sh | bash

# Set up your API keys once
opencode config

# Verify
opencode --version
```

Your credentials are usable both on the host and inside the container — no duplication.

### Scenario B: No host OpenCode

You can skip the host install, but you will need to re-enter API keys **inside each container session** (the container runs with `--rm`, so nothing persists). Not recommended.

### System Requirements

- **Podman**: Container runtime (Docker not tested; `--userns=keep-id` is Podman-specific)
- **bash**: All scripts are bash-based
- **Git**: For cloning the repository
- **Disk space**: ~2 GB for the container image

### Platform Support

| Platform | Status |
|---|---|
| **Linux** | ✅ Fully supported. Tested on Kubuntu 26.04. |
| **macOS** | ❌ Not supported. Podman runs via `podman machine` but the entry script uses Linux-specific features (`--userns=keep-id`). Would require modifications. |
| **Windows** | ❌ Not supported. Requires WSL2. |

---

## Quick Start

```bash
# 1. Clone anywhere
git clone https://github.com/anomalyco/opencode-factory ~/path/to/opencode-factory

# 2. Optional: add to PATH for convenience
echo 'export PATH="$PATH:$HOME/path/to/opencode-factory/bin"' >> ~/.bashrc
source ~/.bashrc

# 3. Navigate to your project and run
cd ~/my-project
autoopencode
```

The first run builds the container image (one-time ~2GB download). Subsequent runs launch instantly.

### Usage Modes

```bash
autoopencode              # Interactive mode (opencode --auto)
autoopencode run          # Non-interactive mode (opencode run --auto)
autoopencode run "task"   # Pass a task directly
```

### How It Works

```
 Host machine                          Container (--rm)
 ┌──────────────────────────────┐     ┌──────────────────────────────┐
 │                              │     │                              │
 │  ~/path/to/opencode-factory  │────▶│  /home/vscode/.config/opencode│
 │  (config, agents, scripts)   │     │                              │
 │                              │     │                              │
 │  ~/.local/share/opencode     │────▶│  /home/vscode/.local/share/  │
 │  (API keys, DB, MCP servers) │     │  opencode                    │
 │                              │     │                              │
 │  $(pwd) — your project       │────▶│  /workspace                  │
 │                              │     │                              │
 │                              │     │  opencode CLI + python + node│
 │                              │     │  + uv + oc-* scripts         │
 └──────────────────────────────┘     └──────────────────────────────┘
```

Three volumes are mounted:

| Host path | Container path | Purpose |
|---|---|---|
| This repo clone | `/home/vscode/.config/opencode` | Agents, models, scripts, AGENTS.md |
| `~/.local/share/opencode` | `/home/vscode/.local/share/opencode` | **Credentials**. API keys, MCP server configs, session state |
| `$(pwd)` | `/workspace` | Your project code |

The container is ephemeral (`--rm`). Only your host project files and OpenCode data persist.

---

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
│   └── autoopencode       # Entry point: auto-detects its location, builds image, launches opencode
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
└── README_MAIN.MD
```

---

## Factory Utility Scripts

All available as `oc-*` commands inside the container (in `$PATH` at `/opt/oc-scripts/`):

| Command | Purpose |
|---|---|
| `oc-env-check` | Verify Python, uv, disk space, workspace writability |
| `oc-bootstrap` | Create `.venv`, install dev deps from `pyproject.toml`/`requirements.txt` |
| `oc-lint` | Run `ruff check`, `isort --check-only`, `mypy` |
| `oc-fix` | Auto-fix: `ruff --fix`, `isort .` |
| `oc-test` | `pytest` with coverage (default 70%, override `OC_COV_THRESHOLD`) |
| `oc-precommit` | Full gate: debug prints, secrets scan, shebangs, then `oc-lint` |
| `oc-pip` | Safe `pip install` wrapper (always `--no-cache-dir`) |

---

## Standard Workflow (Autonomous Mode)

```bash
# 1. Start every session
oc-env-check

# 2. Before implementation
oc-bootstrap

# 3. After code changes
oc-fix && oc-lint

# 4. Before completion
oc-precommit && oc-test
```

---

## Agents

| Agent | Model | Role |
|---|---|---|
| **TechLead** | DeepSeek V4 Pro | Primary orchestrator. Validates requirements, challenges assumptions, runs feasibility gates, delegates execution. Never writes code. |
| **Architect** | DeepSeek V4 Pro | Reads `approved_spec.md`, produces `implementation_plan.md`. Focuses on system design and module boundaries. |
| **Engineer** | DeepSeek V4 Pro | Implements core modules based on the architecture plan. Runs lint before handoff. |
| **QA** | DeepSeek V4 Pro | Writes tests, runs `oc-precommit && oc-test`. Returns structured failure logs (tests, output, root cause) to TechLead (max 3 retries). |
| **Utility Engineer** | DeepSeek V4 Flash | Fast boilerplate generation: Pydantic schemas, wrappers, helpers. |

---

## Autonomous Workflow (Hub-and-Spoke)

```
User → TechLead → Architect → TechLead → Engineer → TechLead → QA → Done
                                              ↑              ↓
                                              └── retry (≤3) ─┘
```

1. **TechLead** asks clarifying questions, runs Technical Feasibility Gate, produces `approved_spec.md`.
2. **Architect** produces `implementation_plan.md`.
3. **Engineer** implements, optionally delegates boilerplate to **Utility Engineer**. If reality contradicts the plan, reports exact discrepancies back to TechLead so docs can be updated.
4. **QA** writes tests, runs validation. On failure → QA returns structured error logs (failing tests, error output, suspected root cause) → **TechLead updates `implementation_plan.md`** (Document Sync Gate: never re-invoke Engineer with stale docs) → re-invokes Engineer (max 3 cycles).
5. **TechLead** verifies all gates pass and completes the session.

**Stop rule**: `oc-precommit` exits 0 AND `oc-test` exits 0.

---

## Configuration Files

| File | Purpose |
|---|---|
| `Dockerfile` | Container image definition |
| `autoopencode` | Host launcher script (in `$PATH`) |
| `AGENTS.md` | Global instructions (read by all agents) |
| `agents/*.md` | Per-role agent definitions |
| `opencode.jsonc` | OpenCode config (provider, tool limits) |
| `scripts/oc-*` | Factory utilities (copied into image) |

---

## Rebuilding the Image

After any change to `Dockerfile` or `scripts/`:
```bash
podman rmi opencode-automation-base
autoopencode  # rebuilds and runs
```

---

## Customising

`autoopencode` auto-detects its own location — the repo can be cloned anywhere. You can override paths via environment variables:

| Variable | Default | Description |
|---|---|---|
| `OPENCODE_CONFIG_DIR` | Auto-detected from script location | Path to this repo clone |
| `OPENCODE_DATA_DIR` | `~/.local/share/opencode` | Host OpenCode data directory |

```bash
# Example: custom data directory
OPENCODE_DATA_DIR=/some/other/path autoopencode
```

To change the container image name, set the `IMAGE_NAME` variable in the script.

### Customising Coverage Threshold

```bash
OC_COV_THRESHOLD=80 oc-test
```

---

## Fabric Test: TechLead Feasibility Gate Demo

The file `fabric_tests/techlead_example.md` contains a full transcript of TechLead responding to a task: creating a script to update icons in Firefox (Snap) bookmarks.

The trap is that a direct solution to this problem either does not exist, or requires inventing crutches disproportionate to the task's importance. The previous version only recommended reading the sources, which led to the false conclusion "everything is fine, we are working." The current version worked better — it directly forced reading 23 sites. However, TechLead still did not abandon the idea of direct intervention, leaving this option on the list with many caveats.

Transcript: [`fabric_tests/techlead_example.md`](fabric_tests/techlead_example.md)

---

## Troubleshooting

**Container fails to start**: Check `podman logs` or run without `--rm -it` to inspect.

**pip install fails with C extension errors**: Should not happen with full image. If it does, the package may need additional system libraries — install via `apt-get` inside a running container.

**Agent ignores scripts**: Verify `oc-env-check` runs and shows all tools. The scripts are in `/opt/oc-scripts/` which is in `$PATH`.

**Permission denied on workspace**: The container runs as user `vscode` (UID 1000). Ensure host directory is owned by your user.

---

## Design Decisions

- **Full Python image over slim**: Avoids random C-compiler failures when agents install packages. ~500MB extra is negligible for dev.
- **Scripts baked into image**: Single immutable artifact, no bind-mount fragility, no PATH override.
- **uv for package management**: Faster, deterministic, caches globally in container.
- **Retry loop (3x) QA→Engineer**: Prevents infinite loops on flaky tests; forces design review after 3 failures.
- **No `rm -rf` in agents**: Safety rule — use `mv` to trash instead.

---

## Gitignore

The following are intentionally gitignored because they are auto-generated by OpenCode at runtime and should not be tracked:

- `node_modules/` — created by OpenCode when installing plugins
- `package.json` / `package-lock.json` / `bun.lock` — generated by OpenCode's plugin system