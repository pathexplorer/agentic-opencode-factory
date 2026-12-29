# OpenCode Code Factory

![factory](cover.webp)

A self-contained OpenCode configuration that doubles as a git repository. Clone it once — get a fully autonomous multi-agent coding environment with containerized execution, lint pipelines, and a hub-and-spoke agent workflow.

OpenCode and project Git operations run inside Podman. The Linux host needs Bash, Python 3 and Podman. The installation example uses Git to download the factory.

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

- Linux on x86_64 or ARM64, with Bash, Python 3 (for profile validation) and rootless Podman.
- Network access and several GB of free disk space for the first image build.
- An OpenRouter account or a ChatGPT account with access to the selected model.

On Kubuntu, install any missing packages and verify Podman as your normal user:

```sh
sudo apt install bash git python3 podman
podman info
```

Installing OpenCode on the host is optional. Sign in separately inside the factory.

### Platform Support

| Platform | Status |
|---|---|
| **Linux** | ✅ Fully supported. Tested on Kubuntu 26.04. |
| **macOS** | ❌ Not supported. Podman runs via `podman machine` but the entry script uses Linux-specific features (`--userns=keep-id`). Would require modifications. |
| **Windows** | ❌ Not supported. Requires WSL2. |

---

## Quick Start

### 1. Clone the factory

```sh
git clone https://github.com/pathexplorer/agentic-opencode-factory.git "$HOME/agentic-opencode-factory"
```

### 2. Make the launcher available

Run this in your current terminal. To keep it available in new terminals, also add the same line to `~/.zshrc` (Zsh) or `~/.bashrc` (Bash).

```sh
export PATH="$HOME/agentic-opencode-factory/bin:$PATH"
```

### 3. Sign in

The first setup builds `opencode-automation-base` if missing. It runs OpenCode V2
`auth login` in a container without a project or automatic approvals. For the
default profile, enter your OpenRouter key at the interactive prompt. If the
local image is stale or unmarked, setup asks you to rebuild before signing in.

```sh
autoopencode setup
autoopencode doctor
```

For OpenAI, enable device code login in **ChatGPT → Settings → Security**.
Setup runs `opencode --standalone auth login openai --method chatgpt-headless` (Codex
device code, legacy). Open the displayed URL in your host browser, enter the
code and approve the login. This avoids a callback to container localhost.

```sh
autoopencode --profile openai setup
autoopencode --profile openai doctor
```

`doctor` checks Podman, local image freshness, configuration files, private storage
and the selected provider in `opencode --standalone auth list --format json`.
It prints no account details, builds nothing and mounts no project. If the
image is missing, run `autoopencode setup`. If it's stale or has no freshness
label, run `autoopencode rebuild`. A stored connection does not guarantee a
valid session, model access or remaining credit.

### 4. Select a project

```sh
autoopencode new demo
autoopencode resume demo run "Describe this project"
autoopencode from /path/to/trusted/repo local-copy
autoopencode clone https://github.com/example/project.git
autoopencode --profile openai clone https://github.com/example/project.git another-copy
autoopencode --profile openai resume another-copy
```

Each project command opens `opencode --standalone mini --agent TechLead --model MODEL` with
interactive permission prompts. V2.6.7 accepts `--model` in `mini` and `run`
but rejects it in the full UI. Each profile allows only its selected provider
to prevent silent fallback. Append `run "PROMPT"` for a single
`opencode --standalone run --auto --agent TechLead --model MODEL` task. Supply one nonempty prompt, starting
with a character other than `-`. The launcher accepts no extra flags. Names
start with an ASCII letter or digit and use up to 128 letters, digits, dots,
underscores or hyphens. `clone` defaults to the URL basename without `.git`.
`resume` reopens the existing directory; it does not select a conversation.
For full-feature work, TechLead is instructed to end a `run --auto` task at any
unconfirmed intake or `GO` / `GO WITH CHANGES` verdict. To continue in a new run,
include the task context and your explicit confirmation of the intake or of
the proposed verdict and scope in the prompt.
Project commands build the image if it is missing. If the local image is stale
or has no freshness label, they stop before creating or importing a project.

**Import trusted repositories only.** The factory suppresses project OpenCode
configuration and plugin discovery while retaining project `AGENTS.md` guidance.
Role permissions govern model tools; trusted project code and live engineering
tools still run with the container user's filesystem and network access.
`from` imports committed HEAD only, excluding uncommitted changes and untracked
files. Both imports clone independently, remove `origin` and leave the source
untouched. Use public HTTPS URLs without credentials. Failed imports can leave
hidden `.import.*` directories for manual review.

### Progress after an interruption

Run `autoopencode status demo` on the host. This reads saved facts with
isolated Python 3, without Git, Podman, profiles, credentials or project code.
It makes no changes. The saved HEAD can be stale. `autoopencode resume demo`
checks live Git state in the container and takes a fresh checkpoint. Projects
without progress start at intake. Opening a project preserves the last phase,
gate result and delivery until new work starts. A delivered commit can coexist
with unrelated working changes.

The helper reserves `.factory/` and adds it to `.git/info/exclude`. Private,
atomically replaced `.factory/state.json` is authoritative; `report.md` is a
derived copy that may lag after a crash. Status regenerates the display from
JSON. These files contain progress and delivery approval metadata, including Git
IDs. They contain no prompts or command output.
This applies to factory progress files only; OpenCode has its own session data.

Inside `/workspace`, inspect `python3 -I /opt/factory-git.py status`, existing
plans and Git changes before deciding where to continue. At actual work
boundaries agents run `python3 -I /opt/factory-git.py phase implementation`
(choices: `intake`, `design`, `implementation`, `qa`). Only `finish` records
delivery. A running gate may have stopped. A passed gate alone does not confirm
a commit. Resume never continues a chat, repeats a command or retries delivery.

**If resume stops for review**, stop all writers first. On the host, inspect
the trusted project in `~/Factory/projects/demo` with `git status --short`,
`git log -1`, `git diff --cached` and `git log -3 refs/checkpoints/demo`.
An unborn branch has no HEAD commit. Compare the saved HEAD and any pending
delivery ID with the current tip and inspect the candidate with `git show ID`.
If the branch advanced but the index did not, preserve the index and reconcile
it manually before continuing. Check for a stale `.git/index.lock` only after
confirming no Git process owns it. Never repeat a pending commit blindly.

For invalid state, an intentional HEAD change or resolved publication, first
back up the project including `.git`. After verifying the intended branch,
index and working files, archive the untracked metadata outside the project
from its root with `mv -- .factory "$(mktemp -d "$HOME/Factory/review.XXXXXXXX")/"`.
This moves a symlink itself. If `.factory` is tracked, resolve the name conflict
in the source and import a fresh copy. Resume initializes new progress against
the reviewed HEAD; previous checkpoint history remains in the original repo.

### Local recovery and QA delivery

Imports run Git in a separate container without provider storage. `from` mounts
the source Git directory read-only with networking disabled. Project launches
initialize plain projects on `main` and checkpoint `/workspace` before starting
OpenCode. The helper prints the local `refs/checkpoints/NAME` ref and commit ID.
Names with consecutive dots or a trailing dot or `.lock` use `%2E` for dots.
Each checkpoint points to the preceding one, independently of branch history.
It captures working files and leaves staging intact. There is no per-edit backup.

Inside `/workspace`, use the printed ref to recover a file to a separate path
for review (replace `demo`, the revision and the file as needed):

```sh
git log --oneline -5 refs/checkpoints/demo
git show refs/checkpoints/demo~1:src/app.py > /tmp/recovered-app.py
```

QA first prepares tests, docs and literal `.env.example` templates, records the
`qa` phase, and returns all task paths, including deletions. Engineering owns
source, docstrings and dependencies, including dependencies requested by QA.

TechLead inspects the full selected changes, including complete untracked files,
then reviews and approves the exact candidate from `/workspace`. Use the same
literal project-relative file paths for both commands, and substitute the
branch, HEAD (or unborn marker), and tree ID reported by `review`:

```sh
python3 -I /opt/factory-git.py review -- src/app.py tests/test_app.py
python3 -I /opt/factory-git.py approve --branch REF --head HEAD_OR_UNBORN --tree TREE -- src/app.py tests/test_app.py
```

In a separate delivery-only assignment, QA takes the reviewed message, tree ID
and identical paths. QA makes no edits or phase change and runs:

```sh
python3 -I /opt/factory-git.py finish -m "fix: handle empty input" -- src/app.py tests/test_app.py
```

`finish` requires a clean index, a local branch, and current approval for the
exact path set and candidate tree. An accepted attempt consumes approval.
`finish` checkpoints the project and provisions
a fresh Python environment from the candidate's dependency inputs and runs
`oc-precommit` and `oc-test` there, in that order. The live `.venv` and unlisted
worktree edits are unavailable to QA. Dependencies must be available to the
fresh environment; `finish` stops if setup fails.

The host Linux kernel must expose Landlock ABI 3 or later to the rootless
container. Landlock restricts filesystem access during setup and both gates;
`finish` stops if it cannot apply the rules. After both gates pass, it rechecks
the live snapshot and Git state, then commits the validated tree locally. QA and
TechLead confirm `delivered` matches live HEAD and
`git rev-parse --verify HEAD^{tree}` matches the approved tree.
Unrelated edits remain in place. Run `autoopencode rebuild` to pick up updated
validation scripts.

Stop for manual review on Git/helper errors or mixed edits in a task file. Nothing
is pushed. Use one writer per project; the branch and index updates are
separate operations, so inspect both after an interruption.

Checkpoints exclude ignored paths (even tracked ones), environments, caches,
build outputs, credential paths and recognized secret patterns. Detection is
heuristic. Existing history is retained, including any previously committed
secrets. Nested repositories, linked worktrees and escaping file links can
block launch. A file over 32 MiB stops checkpointing unless excluded. Keep
large generated artifacts out of Git using the project's `.gitignore`.
Keep projects independent and trusted.

### Persistent storage

| Host path | Container path | Purpose |
|---|---|---|
| Selected config, `agents/`, `AGENTS.md`, `container/plugins/`, `container/skills/` | `/home/vscode/.config/opencode/` | Read-only factory settings, credential guard and shell guidance |
| `~/.local/share/opencode-factory/data` | `/home/vscode/.local/share/opencode` | Writable credentials and sessions shared by both profiles |
| `~/Factory/projects/NAME` | `/workspace` | Only the selected project, writable |
| `container/factory-git.py` | `/opt/factory-git.py` | Read-only checkpoint and delivery helper on project runs |

Every invocation uses `--standalone` for a private OpenCode server and Podman's
default rootless network. Both profiles disable update checks, limit tool output
to 51,200 bytes or 2,000 lines and deny direct `git push` shell commands.
These command rules do not prevent arbitrary code from using the network.

Both profiles deny common credential paths. The plugin checks direct tool
targets, shell references and key signatures in small text reads (up to
256 KiB). Keep `.env.example` limited to placeholders. The shell skill
recommends timeouts, closed stdin for dry runs and a 20,000-byte output cap.
Use trusted projects only: arbitrary code and indirect searches can still
expose credentials in the shared writable store.

Podman removes the container on exit. The launcher ignores personal OpenCode
path overrides and never mounts the caller's directory by default, sibling
projects, host Git credentials or the entire factory checkout. No ports are published.

---

## Reviewing factory skills

Run these commands manually from the factory checkout on the host (Python 3):

```sh
bin/oc-sync --check  # Compare host and factory hashes with the reviewed baseline
bin/oc-sync --diff   # Also show changed pairs, factory to host
bin/oc-sync --apply  # Copy eligible technical-writer changes and update its hashes
```

`--check` and `--diff` are read-only. Exit codes: **0** clean or fully
applied, **1** changes pending review, **2** input or operation error.
Only `technical-writer` can be copied, and only when its host source changed
and its factory file is unchanged. Review the diff before applying. Local
edits remain pending, including when both sides changed.

`bash-context-guard`, `config-manifest`, and `invariant-audit` are always
review-only. `invariant-audit` guides evidence-based reviews in both the factory
and the solo `/audit` command. If the solo copy is missing, review the factory
`container/skills/invariant-audit/SKILL.md` and install a copy at
`~/.config/opencode/skills/invariant-audit/SKILL.md` before running sync.
Port later changes by hand. For each reviewed skill, compare the two `SKILL.md`
files and run `sha256sum` on each. In `skills-baseline.json`, set `source` to the digest
from `~/.config/opencode/skills/<name>/SKILL.md` and `factory` to the digest
from `container/skills/<name>/SKILL.md`. For `technical-writer`, reconcile
edits until both files match byte for byte. Repeat `--check` and review the
Git diff. Each replacement is atomic separately; if the baseline write fails
after a copy, verify both files and reconcile the hashes manually.

The launcher and `doctor` run independently of sync. Containers receive only
the read-only factory skills directory. Agents and plugins never run sync.

### Shared guard acceptance check

Run the probe in the existing factory image with networking disabled. It uses
synthetic files and a local mock provider to check denials, safe reads, and skill
loading. The solo variant also checks that the guard log omits raw arguments.

```sh
podman run --rm --network=none --pull=never \
  -v "$PWD/fabric_tests/offline_guard.py:/probe.py:ro" \
  -v "$PWD/container/plugins:/home/vscode/.config/opencode/plugins:ro" \
  -v "$PWD/container/skills:/home/vscode/.config/opencode/skills:ro" \
  opencode-automation-base python3 -I /probe.py

podman run --rm --network=none --pull=never \
  -v "$PWD/fabric_tests/offline_guard.py:/probe.py:ro" \
  -v "$HOME/.config/opencode/plugins/secret-guard.ts:/solo/plugins/secret-guard.ts:ro" \
  -v "$HOME/.config/opencode/skills/invariant-audit/SKILL.md:/solo/skills/invariant-audit/SKILL.md:ro" \
  opencode-automation-base python3 -I /probe.py --solo-config /solo
```

### Factory role and delivery acceptance check

```sh
TMPDIR=/tmp/opencode python3 -B fabric_tests/offline_roles.py
```

The probe runs both profiles on OpenCode 2.6.7 in disposable, network-disabled
containers. It exercises the real TechLead and child sessions under `--auto`
and compares the delivered tree with TechLead's approval. It uses a loopback
provider and fixture gates under Landlock, so it needs no provider login.

## Repository Structure

```
.
├── AGENTS.md              # Global instructions loaded by all agents
├── Dockerfile             # Container image (Python 3.12, Node 20, opencode CLI, uv)
├── opencode.jsonc         # Development config; no factory restrictions
├── profiles/
│   ├── openrouter.jsonc   # Container-only OpenRouter profile
│   └── openai.jsonc       # Container-only OpenAI profile
├── agents/
│   ├── TechLead.md        # Primary orchestrator (requirement & feasibility gate)
│   ├── Architect.md       # System design, produces implementation_plan.md
│   ├── Engineer.md        # Core implementation
│   ├── QA.md              # Tests, docs, validation
│   └── Utility Engineer.md # Boilerplate, schemas, helpers
├── bin/
│   ├── oc-sync            # Manual host skill review
│   └── autoopencode       # Entry point: auto-detects its location, builds image, launches opencode
├── scripts/
│   ├── oc-env-check       # Verify Python, uv, disk space, workspace
│   ├── oc-bootstrap       # Create .venv, install dev dependencies
│   ├── oc-lint            # ruff + isort --check-only + mypy
│   ├── oc-fix             # Auto-fix lint issues in explicit files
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
| `oc-bootstrap` | Create or reuse `.venv`, install dependencies and verify dev tools |
| `oc-lint` | Run `ruff check`, `isort --check-only`, `mypy` |
| `oc-fix [--] FILE ...` | Auto-fix with Ruff and isort in explicit files, respecting configured exclusions |
| `oc-test` | `pytest` with coverage (default 70%, override `OC_COV_THRESHOLD`) |
| `oc-precommit` | Full gate: debug prints, secrets scan, shebangs, then `oc-lint` |
| `oc-pip` | Safe `pip install` wrapper (always `--no-cache-dir`) |

With `pyproject.toml`, `oc-bootstrap` declares pytest, pytest-cov, Ruff,
isort and mypy via `uv add --dev`, then runs `uv sync --all-extras --dev`.
Otherwise it installs `requirements.txt` or, if absent, `requirements-dev.txt`
when available, followed by the same tools. Installation and verification
errors stop bootstrap.

Run `oc-fix`, `oc-lint` and `oc-test` from the project root. They use the
local `.venv` without activation. Only when `.venv` is absent do they try
commands on `PATH` and then Python modules. Missing tools and failed checks
return a nonzero status. `oc-test` runs pytest once, targeting `tests/`,
then `test/` in order of preference, otherwise using pytest discovery.

`oc-fix` requires at least one existing regular file inside the project.
It accepts relative and in-project absolute paths and rejects directories,
symlink paths, and files with multiple hard links before running either formatter.

Python module invocations use isolated mode (`python3 -I -m`) so project
files cannot shadow the tools at startup. This ignores `PYTHONPATH` and
leaves the working directory off the initial import path. If tests import
uninstalled modules from the project root (for example, `tests/test_example.py`
imports `example.py`), configure pytest in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
pythonpath = ["."]
```

---

## Standard Workflow (Autonomous Mode)

```bash
# 1. Start every session
oc-env-check

# 2. Before implementation
oc-bootstrap

# 3. After code changes: list only assigned Python files
oc-fix -- path/to/assigned.py && oc-lint
# If there are no assigned Python files, run only oc-lint

# 4. QA prepares; TechLead reviews and approves; QA runs finish separately
```

---

## Agents

The default `openrouter` profile uses `openrouter/deepseek/deepseek-v4.1-flash-1214`.
Pass `--profile openai` before any command for `openai/gpt-6.3-astra`.
Subagents inherit the parent session model. Both profiles use these roles:

| Agent | Role |
|---|---|
| **TechLead** | Primary orchestrator. Validates requirements, runs feasibility gates, delegates work, and reviews and approves the exact delivery candidate. |
| **Architect** | Reads `approved_spec.md`, produces `implementation_plan.md`. Focuses on system design and module boundaries. |
| **Engineer** | Owns source, docstrings and dependency files. Runs lint before handoff. |
| **QA** | Prepares tests, docs and literal `.env.example` templates, then runs `finish` in a delivery-only assignment after approval. |
| **Utility Engineer** | Fast boilerplate generation: Pydantic schemas, wrappers, helpers. |

---

## Autonomous Workflow (Hub-and-Spoke)

Permissions restrict launch targets. Sequencing relies on `AGENTS.md`: only
TechLead assigns work, one child at a time, and reviews each explicit return.
TechLead may edit `approved_spec.md` and `implementation_plan.md`; Architect
may edit `implementation_plan.md`. Both profiles use native OpenCode role
allowlists and shared policies. The factory guard rejects linked mutation paths.

- **Full feature:** TechLead confirms intake, checks feasibility and stops on
  `NO-GO`. After user approval, TechLead writes `approved_spec.md`, assigns
  Architect and reviews `implementation_plan.md` before assigning Engineer.
- **Fast-Track:** For isolated maintenance without architectural impact,
  TechLead gives Engineer scoped instructions, skipping the spec and Architect.

On either route, Engineer can pause and return boilerplate requirements.
TechLead assigns Utility Engineer, reviews its files and `oc-fix` result,
then reassigns Engineer to integrate and follow the validation step above.
After implementation review, TechLead assigns QA preparation, reviews and
approves the returned candidate, then assigns QA delivery separately.
For precommit or test failures, TechLead updates the plan and affected spec
or Fast-Track instructions with QA's diagnosis before assigning fixes and
repeating QA preparation, review and approval. After 3 retries beyond the
initial attempt, stop for design review.

Delivery requires successful `finish`, `delivered` matching live HEAD, and a
HEAD tree matching TechLead's approval.
Never repeat an existing delivery. Missing or ambiguous returns, invalid state,
HEAD drift, Git/helper errors or pending publication require manual review.

---

## Configuration Files

| File | Purpose |
|---|---|
| `Dockerfile` | Container image definition |
| `autoopencode` | Host launcher script (in `$PATH`) |
| `AGENTS.md` | Global instructions (read by all agents) |
| `agents/*.md` | Per-role agent definitions |
| `opencode.jsonc` | Development config; factory restrictions apply only inside containers |
| `profiles/openrouter.jsonc`, `profiles/openai.jsonc` | Container-only model, provider policy, permissions and tool limits |
| `scripts/oc-*` | Factory utilities (copied into image) |

---

## Rebuilding the Image

After changing `Dockerfile`, `scripts/`, or the requested OpenCode version, or
to replace an older unmarked image:
```bash
autoopencode rebuild
```

Rebuilding does not require sign-in or mount credentials. The factory tag is
updated after a successful build. If you pin `OPENCODE_VERSION`, use the same
value for the rebuild and subsequent `doctor`, `setup`, and project commands.
The default `latest` selects a release at build time. Freshness checks use local
inputs only and do not look up newer releases when you launch a project.

---

## Customising

`autoopencode` locates configuration relative to the launcher. Keep the factory
checkout outside production storage.

| Variable | Default | Description |
|---|---|---|
| `OPENCODE_VERSION` | `latest` | GitHub release tag used at build time. Rebuild the image to change versions. |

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

**Permission denied on workspace**: Podman maps your user to `vscode` with `--userns=keep-id:uid=1000,gid=1000`. Check that you own `~/.local/share/opencode-factory`, its `data` directory and `~/Factory/projects` with mode `700` and can write to the selected project. An existing `~/Factory` keeps its permissions.

---

## Design Decisions

- **Full Python image over slim**: Avoids random C-compiler failures when agents install packages. ~500MB extra is negligible for dev.
- **Scripts baked into image**: Single immutable artifact, no bind-mount fragility, no PATH override.
- **uv for package management**: Faster, deterministic, caches globally in container.
- **Retry limit**: TechLead allows three correction cycles after the initial QA attempt.
- **No `rm -rf` in agents**: Safety rule — use `mv` to trash instead.

---

## Gitignore

The following are intentionally gitignored because they are auto-generated by OpenCode at runtime and should not be tracked:

- `node_modules/` — created by OpenCode when installing plugins
- `package.json` / `package-lock.json` / `bun.lock` — generated by OpenCode's plugin system
