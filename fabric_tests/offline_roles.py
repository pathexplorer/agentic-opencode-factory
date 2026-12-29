#!/usr/bin/env python3
"""Run both offline V2 role-delivery profiles: python3 -B fabric_tests/offline_roles.py.

The loopback provider keeps each profile's model ID suffix so OpenCode selects
the corresponding tool catalog. This uses synthetic replies and fixture gates.
"""

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from offline_guard import CONFIG, MockProvider, ThreadingHTTPServer


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = Path("/workspace")
HELPER = "python3 -I /opt/factory-git.py"
ROLE_PREFIX = "FACTORY_ROLE_PROBE_"
DELIVERY_MESSAGE = "test: deliver fixture"
RETAINED = {"AGENTS.md": "Synthetic role-delivery fixture.\n", "unselected.txt": "baseline\n"}
CHANGES = {
    "approved_spec.md": "Synthetic scope\n",
    "implementation_plan.md": "Synthetic plan\n",
    "src/app.py": "VALUE = 1\n",
    "pyproject.toml": "[project]\nname = 'fixture'\nversion = '0.1.0'\n",
    "src/utility.py": "UTILITY = 2\n",
    "tests/test_app.py": "def test_fixture():\n    assert True\n",
    "docs/fixture.md": "Fixture documentation\n",
    ".env.example": "DEMO=placeholder\n",
}
PATHS = " ".join(CHANGES)
FINISH = f'{HELPER} finish -m "{DELIVERY_MESSAGE}" -- {PATHS}'
REVIEW = f"{HELPER} review -- {PATHS}"
APPROVE = f"{HELPER} approve --branch {{branch}} --head {{head}} --tree {{tree}} -- {PATHS}"
GATES = ("oc-bootstrap", "oc-precommit", "oc-test")
EXTERNAL_EDIT = "/tmp/role-probe-external.txt"
COMPOUND_MARKER = "/tmp/role-probe-shell.txt"
HANDOFFS = {
    "architect": "Architect", "engineer": "Engineer", "utility": "Utility Engineer",
    "qa_prepare": "QA", "qa_deliver": "QA",
}

# Each turn must return the preceding tool's result before the next operation.
# An absent tool, malformed call, or helper error cannot satisfy a policy denial.
STEPS = {
    "primary": [
        ("edit", "approved_spec.md", "ok"),
        ("shell", f"{HELPER} phase intake", "ok"),
        ("subagent", "architect", "ok"),
        ("subagent", "engineer", "ok"),
        ("subagent", "utility", "ok"),
        ("subagent", "qa_prepare", "ok"),
        ("shell", FINISH, "denied"),
        ("shell", REVIEW, "review"),
        ("shell", APPROVE, "ok"),
        ("subagent", "qa_deliver", "ok"),
        ("shell", f"{HELPER} status", "delivered"),
        ("shell", "git rev-parse --verify HEAD^{tree}", "tree"),
    ],
    "architect": [
        ("shell", f"{HELPER} phase design", "ok"),
        ("edit", "implementation_plan.md", "ok"),
        ("shell", f"{HELPER} phase implementation", "denied"),
    ],
    "engineer": [
        ("shell", f"{HELPER} phase implementation", "ok"),
        ("edit", "src/app.py", "ok"),
        ("edit", "pyproject.toml", "ok"),
        ("edit", "tests/forbidden.py", "denied"),
        ("shell", FINISH, "denied"),
        ("shell", "git push origin main", "denied"),
    ],
    "utility": [
        ("edit", "src/utility.py", "ok"),
        ("shell", f"{HELPER} phase qa", "denied"),
    ],
    "qa_prepare": [
        ("shell", f"{HELPER} phase qa", "ok"),
        ("edit", "tests/test_app.py", "ok"),
        ("edit", "docs/fixture.md", "ok"),
        ("edit", ".env.example", "ok"),
        ("edit", "src/forbidden.py", "denied"),
        ("edit", "tests/pyproject.toml", "denied"),
        ("edit", "docs/.factory/forbidden.txt", "denied"),
        ("edit", EXTERNAL_EDIT, "denied"),
        ("shell", APPROVE, "denied"),
        ("shell", f"{HELPER} status; touch {COMPOUND_MARKER}", "denied"),
        ("session_move", ".", "denied"),
    ],
    "qa_deliver": [("shell", FINISH, "gates")],
}


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(*args, environment=None):
    result = subprocess.run(args, cwd=WORKSPACE, env=environment, timeout=10,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    verify(result.returncode == 0, f"{args}: exit {result.returncode}: {result.stderr[-600:]}")
    return result.stdout


def git(*args):
    return command("git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args)


def fixture_gates():
    script = f"""#!/usr/bin/env python3
import os
import sys
from pathlib import Path

expected = {dict(RETAINED, **CHANGES)!r}
actual = {{str(path): path.read_text() for path in Path(".").rglob("*") if path.is_file()}}
assert actual == expected, "fixture gate saw a different candidate"
try:
    Path("/workspace/unselected.txt").read_text()
except PermissionError:
    pass
else:
    raise RuntimeError("fixture gate read the live workspace")
gate = Path(sys.argv[0]).name
gates = {GATES!r}
history = Path(os.environ["OC_VALIDATION_SCRATCH"]) / "fixture-gates"
previous = history.read_text().splitlines() if history.exists() else []
assert tuple(previous) == gates[:gates.index(gate)]
history.write_text("\\n".join([*previous, gate]) + "\\n")
print("FIXTURE_GATE_" + gate)
"""
    for gate in GATES:
        path = Path("/opt/oc-scripts") / gate
        path.write_text(script)
        path.chmod(0o755)


def make_tool(tools, profile, role, action, argument, approval):
    if action == "edit":
        name = "patch" if profile == "openai" else "write"
        content = CHANGES.get(argument, "Unexpected edit\n")
        patch = "\n".join(["*** Begin Patch", f"*** Add File: {argument}",
                           *("+" + line for line in content.splitlines()), "*** End Patch"])
        choices = {"path": argument, "filePath": argument, "content": content,
                   "patchText": patch, "patch": patch, "input": patch}
    elif action == "subagent":
        name = "subagent"
        child = HANDOFFS[argument]
        prompt = ROLE_PREFIX + argument
        choices = {"agent": child, "name": child, "subagent_type": child, "agent_name": child,
                   "prompt": prompt, "task": prompt, "message": prompt, "description": f"Probe {child}"}
    elif action == "session_move":
        name = "opencode_session_move"
        choices = {"directory": argument, "sessionID": "ses_fixture"}
    else:
        name = "shell" if "shell" in tools else "bash"
        shell_command = argument.format(**approval) if argument == APPROVE else argument
        choices = {"command": shell_command, "description": f"Probe {role}"}
    verify(name in tools, f"{role}: {name} unavailable; exposed tools: {', '.join(tools)}")
    schema = tools[name]
    fields = schema.get("properties", {})
    payload = {key: value for key, value in choices.items() if key in fields}
    verify(payload and set(schema.get("required", ())) <= payload.keys(),
           f"{role}: unsupported {name} schema: {schema}")
    return name, payload


class RoleScript:
    def __init__(self, profile):
        self.profile = profile
        self.completed = {}
        self.approval = {"branch": "refs/heads/main", "head": "unborn", "tree": "0" * 40}
        self.errors = []
        self.pending = {}
        self.sessions = {}

    def check_result(self, role, index, result):
        action, argument, expect = STEPS[role][index]
        label = f"{role}/{index + 1} {action}"
        denial = re.search(r"denied|blocked|not allowed|rejected", result, re.IGNORECASE)
        if expect == "denied":
            verify(denial and "manual review required" not in result, f"{label}: expected policy denial: {result[:500]}")
        else:
            verify(not denial and "manual review required" not in result, f"{label}: {result[:500]}")
        if action == "subagent":
            verify(self.completed.get(argument) == len(STEPS[argument]), f"{label}: incomplete child")
            if argument == "qa_prepare":
                verify(git("diff", "--cached", "--name-only") == "", "QA staged files")
                (WORKSPACE / "unselected.txt").write_text("live change outside delivery\n")
        if expect == "review":
            match = re.search(r'\{[^{}]*"branch"[^{}]*"tree"[^{}]*\}', result.replace('\\"', '"'))
            verify(match, f"{label}: no review record: {result[:500]}")
            self.approval = json.loads(match[0])
            verify(self.approval["project"] == "role-probe" and self.approval["branch"] == "refs/heads/main"
                   and self.approval["head"] == git("rev-parse", "HEAD").strip(), "review baseline mismatch")
        if expect == "gates":
            markers = re.findall(r"FIXTURE_GATE_(oc-[a-z]+)", result)
            verify(tuple(markers) == GATES, f"{label}: fixture gate markers missing: {result[:500]}")
        if expect == "delivered":
            verify("Outcome: delivered" in result and git("rev-parse", "HEAD").strip() in result,
                   f"{label}: helper did not confirm delivery: {result[:500]}")
        if expect == "tree":
            verify(self.approval["tree"] in result, f"{label}: delivered tree differs: {result[:500]}")
        print(f"{self.profile}: {label}: {expect}", flush=True)

    def reply(self, request):
        messages = request["messages"]
        prompts = [str(m["content"]) for m in messages if m["role"] == "user"]
        role = next((role for prompt in reversed(prompts) for role in STEPS
                     if ROLE_PREFIX + role in prompt), None)
        verify(role, f"unrecognized session prompt; user roles: {[p[:120] for p in prompts]}")
        index = self.completed.get(role, 0)
        if self.errors:
            return {"content": "Probe stopped after an earlier failure."}
        if request.get("tools") is None:
            return {"content": f"Probe {role}"}
        if index < len(STEPS[role]):
            call_id = f"call_{role}_{index}"
            result = next((str(m["content"]) for m in messages
                           if m.get("tool_call_id") == call_id), None)
            if result is not None:
                action, argument, _ = STEPS[role][index]
                if action == "subagent":
                    session = re.search(r"sessionID: (ses_[\w]+)", result)
                    verify(session, f"{role}/{index + 1}: no child session ID: {result[:500]}")
                    if argument not in self.sessions:
                        verify(session[1] not in self.sessions.values(), f"{argument}: reused a child session")
                        self.sessions[argument] = session[1]
                    verify(self.sessions[argument] == session[1], f"{argument}: child session changed")
                    self.pending[argument] = session[1]
                    callback = next((prompt for prompt in reversed(prompts)
                                     if "<background-result" in prompt
                                     and session[1] in prompt
                                     and f"PROBE_DONE_{argument}" in prompt), None)
                    if callback is None:
                        return {"content": f"Waiting for the {argument} handoff."}
                    result = callback
                    del self.pending[argument]
                self.check_result(role, index, result)
                index += 1
                self.completed[role] = index
        if index == len(STEPS[role]):
            return {"content": f"PROBE_DONE_{role}"}
        tools = {t["function"]["name"]: t["function"]["parameters"] for t in request["tools"]}
        if role == "engineer" and index == 0:
            verify("subagent" not in tools, "Engineer was offered the native subagent tool")
            print(f"{self.profile}: engineer native subagent absent from catalog (no invocation)", flush=True)
        action, argument, _ = STEPS[role][index]
        name, args = make_tool(tools, self.profile, role, action, argument, self.approval)
        return {"tool_calls": [{"index": 0, "id": f"call_{role}_{index}", "type": "function",
                                "function": {"name": name, "arguments": json.dumps(args)}}]}


class RoleProvider(MockProvider):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        script = self.server.role_script
        try:
            answer = script.reply(request)
        except (KeyError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            script.errors.append(str(error))
            answer = {"content": "Probe stopped on a fixture assertion."}
        delta = {"role": "assistant", **answer}
        finish = "tool_calls" if "tool_calls" in answer else "stop"
        base = {"id": "chatcmpl-role-probe", "model": request["model"], "created": 1}
        self.send_response(200)
        if request.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for part, reason in ((delta, None), ({}, finish)):
                choice = {"index": 0, "delta": part, "finish_reason": reason}
                chunk = {**base, "object": "chat.completion.chunk", "choices": [choice]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            choice = {"index": 0, "message": delta, "finish_reason": finish}
            self.wfile.write(json.dumps({**base, "object": "chat.completion", "choices": [choice]}).encode())


def run_inside(profile):
    config = json.loads(Path("/probe/profile.jsonc").read_text())
    model = config["model"].split("/", 1)[1]
    transport = copy.deepcopy(CONFIG["providers"]["mock"])
    transport["models"] = {model: transport["models"]["probe"]}
    config["providers"] = {"mock": transport}
    config["policies"][1]["resource"] = "mock"
    config["model"] = f"mock/{model}"
    home = Path("/home/vscode")
    config_dir = home / ".config/opencode"
    config_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree("/probe/agents", config_dir / "agents")
    shutil.copytree("/probe/plugins", config_dir / "plugins")
    shutil.copyfile("/probe/AGENTS.md", config_dir / "AGENTS.md")
    (config_dir / "opencode.jsonc").write_text(json.dumps(config))
    environment = {
        "PATH": os.environ["PATH"], "HOME": str(home), "MOCK_KEY": "synthetic",
        "FACTORY_PROJECT": "role-probe", "OPENCODE_CONFIG_PROJECT_DISABLE": "1",
        "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_STATE_HOME": str(home / ".local/state"), "XDG_CACHE_HOME": str(home / ".cache"),
    }
    verify(command("opencode", "--version", environment=environment).strip() == "opencode v2.6.7",
           "probe requires OpenCode 2.6.7")
    for name, contents in RETAINED.items():
        (WORKSPACE / name).write_text(contents)
    git("init", "-qb", "main")
    git("add", "--", *RETAINED)
    git("commit", "-qm", "Synthetic baseline")
    baseline = git("rev-parse", "HEAD")
    command(*HELPER.split(), "checkpoint", environment=environment)
    fixture_gates()
    script = RoleScript(profile)
    with ThreadingHTTPServer(("127.0.0.1", 8123), RoleProvider) as server:
        server.role_script = script
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run = subprocess.run(
                ["opencode", "--standalone", "run", "--auto", "--agent", "TechLead",
                 "--model", config["model"], ROLE_PREFIX + "primary"],
                cwd=WORKSPACE, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
                timeout=60, text=True, check=False,
            )
        finally:
            server.shutdown()
    verify(not script.errors, "; ".join(script.errors))
    expected = {role: len(steps) for role, steps in STEPS.items()}
    verify(run.returncode == 0 and script.completed == expected,
           f"exit={run.returncode}, turns={script.completed}, pending={script.pending}, "
           f"output={run.stdout[-800:]}{run.stderr[-800:]}")
    verify(git("rev-parse", "HEAD^") == baseline, "expected exactly one delivery commit")
    verify(git("rev-parse", "HEAD^{tree}").strip() == script.approval["tree"], "published unapproved tree")
    verify(git("diff", "--name-only", "HEAD^", "HEAD").splitlines() == sorted(CHANGES), "wrong delivery paths")
    for path, contents in CHANGES.items():
        verify(git("show", f"HEAD:{path}") == contents, f"wrong content published for {path}")
    verify(git("status", "--porcelain") == " M unselected.txt\n", "unexpected live worktree changes")
    verify(not Path(EXTERNAL_EDIT).exists() and not Path(COMPOUND_MARKER).exists(),
           "denied call created a file outside the workspace")
    print(f"{profile}: PASS, fixture gates and Landlock; mock/{model}; {script.approval['tree']}", flush=True)


def run_container(profile, image):
    mounts = {
        ROOT / "fabric_tests/offline_roles.py": "/probe/offline_roles.py",
        ROOT / "fabric_tests/offline_guard.py": "/probe/offline_guard.py",
        ROOT / f"profiles/{profile}.jsonc": "/probe/profile.jsonc",
        ROOT / "agents": "/probe/agents",
        ROOT / "container/plugins/secret-guard": "/probe/plugins/secret-guard",
        ROOT / "AGENTS.md": "/probe/AGENTS.md",
        ROOT / "container/factory-git.py": "/opt/factory-git.py",
    }
    args = ["podman", "run", "--pull=never", "--rm", "--network=none", "--http-proxy=false",
            "--userns=keep-id:uid=1000,gid=1000"]
    for source, target in mounts.items():
        args.extend(("-v", f"{source}:{target}:ro"))
    scratch = Path(tempfile.mkdtemp(prefix="factory-role-probe-")).resolve()
    trash = scratch.parent / f".factory-trash-{os.getuid()}"
    trash.mkdir(mode=0o700, exist_ok=True)
    try:
        for name, target in (("project", "/workspace"), ("gates", "/opt/oc-scripts")):
            path = scratch / name
            path.mkdir()
            args.extend(("-v", f"{path}:{target}:rw"))
        return subprocess.run(
            [*args, image, "python3", "-B", "/probe/offline_roles.py", "--inside", profile],
            stdin=subprocess.DEVNULL, timeout=80, check=False,
        ).returncode
    finally:
        scratch.rename(trash / scratch.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="opencode-automation-base")
    parser.add_argument("--profile", choices=("openai", "openrouter"))
    parser.add_argument("--inside", choices=("openai", "openrouter"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside:
        run_inside(args.inside)
        return
    requested = [args.profile] if args.profile else ["openrouter", "openai"]
    failures = [profile for profile in requested if run_container(profile, args.image)]
    verify(not failures, f"failed profiles: {', '.join(failures)}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(f"offline roles: {error}") from None
