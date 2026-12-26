# OpenCode Code Factory

![factory](cover.webp)

A self-contained OpenCode configuration that doubles as a git repository. Clone it once — get a fully autonomous multi-agent coding environment with containerized execution, lint pipelines, and a hub-and-spoke agent workflow.

OpenCode and the development tools run inside Podman. The Linux host needs Bash, Git and Podman.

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
- `opencode` CLI (latest GitHub release by default when building the image)
- Factory scripts at `/opt/oc-scripts/` (in PATH)

---

## Prerequisites

- Linux on x86_64 or ARM64, with Bash, Git and rootless Podman.
- Network access and several GB of free disk space for the first image build.
- A DeepSeek API key for the bundled agents, unless you already have DeepSeek connected in your OpenCode data directory.

On Kubuntu, install any missing packages and verify Podman as your normal user:

```sh
sudo apt install bash git podman
podman info
```

Installing OpenCode on the host is optional. The launcher shares `~/.local/share/opencode` with the container by default.

### Platform Support

| Platform | Status |
|---|---|
| **Linux** | ✅ Fully supported. Tested on Kubuntu 26.04. |
| **macOS** | ❌ Not supported. Podman runs via `podman machine` but the entry script uses Linux-specific features (`--userns=keep-id`). Would require modifications. |
| **Windows** | ❌ Not supported. Requires WSL2. |

---

## Quick Start

### 1. Clone the factory and prepare the data directory

```sh
git clone https://github.com/pathexplorer/agentic-opencode-factory.git "$HOME/agentic-opencode-factory"
mkdir -p "$HOME/.local/share/opencode"
```

### 2. Make the launcher available

Run this in your current terminal. To keep it available in new terminals, also add the same line to `~/.zshrc` (Zsh) or `~/.bashrc` (Bash).

```sh
export PATH="$HOME/agentic-opencode-factory/bin:$PATH"
```

### 3. Launch from a trusted project

Replace `/path/to/your/project` with your project directory. The launcher enables `--auto` and gives the container write access to the current directory, factory clone and OpenCode data.

```sh
cd /path/to/your/project && autoopencode
```

Podman builds `opencode-automation-base` on first launch and reuses it on subsequent runs.

### 4. Connect DeepSeek

If DeepSeek is not already connected, type `/connect` in the OpenCode interface, select **DeepSeek** and enter your API key. Credentials saved in the mounted data directory persist across sessions.

### Usage Modes

```bash
autoopencode              # Interactive mode (opencode --auto)
autoopencode run "task"   # Run a single task (opencode run --auto)
```

### How It Works

```
 Host machine                          Container (--rm)
 ┌──────────────────────────────┐     ┌──────────────────────────────┐
 │                              │     │                              │
 │  ~/agentic-opencode-factory  │────▶│  /home/vscode/.config/opencode│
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

Podman removes the container on exit (`--rm`). Changes in all three mounted directories persist on the host.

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
└── README.MD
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

After changing `Dockerfile` or `scripts/`, run these commands from your project directory:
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
| `OPENCODE_VERSION` | `latest` | GitHub release tag used at build time. Rebuild the image to change versions. |

```bash
# Example: custom data directory
mkdir -p "$HOME/.local/share/opencode-factory"
OPENCODE_DATA_DIR="$HOME/.local/share/opencode-factory" autoopencode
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

**Container fails to start**: Check the terminal output and verify that the host data directory exists. Podman removes the container on exit.

**pip install fails with C extension errors**: Should not happen with full image. If it does, the package may need additional system libraries — install via `apt-get` inside a running container.

**Agent ignores scripts**: Verify `oc-env-check` runs and shows all tools. The scripts are in `/opt/oc-scripts/` which is in `$PATH`.

**Permission denied on workspace**: Podman uses `--userns=keep-id`. Check that your host user can write to the mounted directories. The image uses `/home/vscode` (UID 1000) for configuration and data; a different host UID may cause permission issues.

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
