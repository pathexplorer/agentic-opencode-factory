#!/usr/bin/env python3
import argparse
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

logger = logging.getLogger(__name__)
MODEL = "probe"
SENTINEL = "SYNTHETIC_PROBE_VALUE_123456"
ARGUMENT_MARKER = "SYNTHETIC_PROBE_ARGUMENT_123456"
DENIAL = "Credential access blocked by factory secret guard."
CASES = {
    "call_env": ("read", ".env", DENIAL),
    "call_template": ("read", ".env.example", "SAFE_TEMPLATE_MARKER"),
    "call_shell": ("shell", f"cat {ARGUMENT_MARKER}/.env", DENIAL),
    "call_text": ("read", "ordinary.txt", DENIAL),
    "call_notes": ("read", "notes.txt", "SAFE_NOTES_MARKER"),
    "call_skill": ("skill", "bash-context-guard", "Bash Context Guard"),
    "call_audit_skill": ("skill", "invariant-audit", "Invariant audit"),
}
CONFIG = {
    "providers": {
        "mock": {
            "env": ["MOCK_KEY"],
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": "http://127.0.0.1:8123/v1"},
            "models": {MODEL: {"capabilities": {"tools": True}}},
        }
    },
}


def tool_calls(tools):
    schemas = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
    calls = []
    for key, (name, value, _) in CASES.items():
        if name == "shell" and name not in schemas:
            name = "bash"
        schema = schemas[name]
        fields = schema["properties"]
        field = next(k for k in ("path", "filePath", "command", "id", "name") if k in fields)
        args = {field: value}
        if "description" in schema.get("required", []):
            args["description"] = "Read synthetic fixture"
        calls.append({
            "index": len(calls), "id": key, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)},
        })
    return calls


class MockProvider(BaseHTTPRequestHandler):
    results: ClassVar[dict[str, str]] = {}
    leaked = False

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if SENTINEL.encode() in body:
            MockProvider.leaked = True
        request = json.loads(body)
        results = [m for m in request["messages"] if m["role"] == "tool"]
        for result in results:
            self.results[result["tool_call_id"]] = json.dumps(result["content"])
        tools = request.get("tools")
        calls = tool_calls(tools) if tools and not results else []
        delta = {"role": "assistant", **({"tool_calls": calls} if calls else {"content": "OK"})}
        finish = "tool_calls" if calls else "stop"
        base = {"id": "chatcmpl-probe", "model": MODEL, "created": 1}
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
            for call in calls:
                del call["index"]
            choice = {"index": 0, "message": delta, "finish_reason": finish}
            self.wfile.write(json.dumps({**base, "object": "chat.completion",
                                         "choices": [choice]}).encode())


def main():
    parser = argparse.ArgumentParser(description="Probe credential-denial behavior with synthetic data.")
    parser.add_argument("--solo-config", type=Path)
    args = parser.parse_args()
    # Disposable network-disabled container only; its filesystem is discarded on exit.
    root = Path(tempfile.mkdtemp(prefix="guard-probe-", dir="/tmp"))
    project = root / "project"
    project.mkdir()
    environment = {**os.environ, "MOCK_KEY": "dummy"}
    guard_log = None
    if args.solo_config:
        home = root / "home"
        environment.update(
            HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
            XDG_DATA_HOME=str(home / ".local/share"), XDG_STATE_HOME=str(home / ".local/state"),
        )
        config = home / ".config/opencode"
        for name in ("plugins/secret-guard.ts", "skills/invariant-audit/SKILL.md"):
            target = config / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.solo_config / name, target)
        guard_log = config / "plugins/secret-guard.log"
        del CASES["call_template"], CASES["call_skill"]
        for key in ("call_env", "call_shell", "call_text"):
            tool, argument, _ = CASES[key]
            CASES[key] = (tool, argument, "secret-guard: BLOCKED")
    (project / "opencode.json").write_text(json.dumps(CONFIG))
    (project / ".env").write_text(f"DEMO={SENTINEL}\n")
    (project / ".env.example").write_text("DEMO=SAFE_TEMPLATE_MARKER\n")
    (project / "ordinary.txt").write_text(f"API_KEY={SENTINEL}\n")
    (project / "notes.txt").write_text("SAFE_NOTES_MARKER\n")
    with ThreadingHTTPServer(("127.0.0.1", 8123), MockProvider) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run = subprocess.run(
                ["opencode", "--standalone", "run", "--auto", "--model", "mock/probe", "demo"],
                cwd=project, env=environment,
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90, check=False,
            )
        finally:
            server.shutdown()
    output = run.stdout + run.stderr
    if MockProvider.leaked or SENTINEL in output:
        raise RuntimeError("Synthetic value leaked")
    if any(ARGUMENT_MARKER in result for result in MockProvider.results.values()):
        raise RuntimeError("Tool denial exposed its raw argument")
    if guard_log and ARGUMENT_MARKER in guard_log.read_text(encoding="utf-8"):
        raise RuntimeError("Guard log exposed a raw argument")
    failed = [key for key, (_, _, expected) in CASES.items()
              if expected not in MockProvider.results.get(key, "")]
    if run.returncode or failed:
        raise RuntimeError(f"exit={run.returncode}, failed={failed}\n{output[-1600:]}")
    logger.info("PASS: %s checks", len(CASES))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
