import json
import os
import shutil
import subprocess
import tempfile
import unittest
from fnmatch import fnmatchcase
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1]
LAUNCHER = CONFIG / "bin/autoopencode"
URL = "https://example.invalid/team/sample.git"
GIT = shutil.which("git", path=os.defpath)
IMAGE = "opencode-automation-base"

PODMAN = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["HOME"] + "/calls", "a") as log:
    print(json.dumps(args), file=log)
if args[0] == os.getenv("FAIL"):
    print("fake-secret", file=sys.stderr)
    sys.exit(1)
if args[0] == "run" and args[-2] == "import":
    for i, arg in enumerate(args):
        if arg == "-e":
            key, value = args[i + 1].split("=", 1)
            os.environ[key] = value
    workspace, = [a.removesuffix(":/workspace:rw") for a in args if a.endswith(":/workspace:rw")]
    assert os.path.dirname(workspace) == os.environ["HOME"] + "/Factory/projects"
    assert os.path.basename(workspace).startswith(".import.")
    os.chdir(workspace)
    if args[-1] == "/source":
        assert os.environ["GIT_ALLOW_PROTOCOL"] == "file"
        args[-1] = os.environ["HOME"] + "/source/.git"
    else:
        assert os.environ["GIT_ALLOW_PROTOCOL"] == "https"
        assert args[-1] == "https://example.invalid/team/sample.git"
        args[-1] = os.environ["HOME"] + "/source"
        os.environ["GIT_ALLOW_PROTOCOL"] = "file"
    os.execvp("bash", args[-5:])
if "list" in args:
    print(os.environ["AUTH"])
"""


@unittest.skipIf(os.geteuid() == 0, "launcher requires a non-root user")
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="factory QA ")).resolve()
        trash = self.home.parent / f".factory-trash-{os.getuid()}"
        trash.mkdir(mode=0o700, exist_ok=True)
        self.addCleanup(self.home.rename, trash / self.home.name)
        self.root = self.home / ".local/share/opencode-factory"
        self.projects = self.home / "Factory/projects"
        self.log = self.home / "calls"
        self.source = self.home / "source"
        self.source.mkdir()
        path = self.home / "podman"
        path.write_text(PODMAN)
        path.chmod(0o700)
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.home}:{os.defpath}",
            "OPENCODE_DATA_DIR": str(self.home / "personal"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "AUTH": '[{"id":"openrouter","connections":["fake-secret"]}]',
        }

    def invoke(self, *args, success=True, launcher=LAUNCHER):
        self.log.write_text("")
        result = subprocess.run(
            [launcher, *args], env=self.env, cwd=self.source, timeout=8,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
        )
        self.assertNotIn("fake-secret", result.stdout + result.stderr)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.output = result.stdout
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def check_run(self, calls, command, project=None, openai=False, tty=True):
        runs = [args for args in calls if args[0] == "run"]
        self.assertEqual(len(runs), 1)
        dest = "/home/vscode/.config/opencode"
        settings = f"profiles/{'openai' if openai else 'openrouter'}.jsonc"
        expected = [
            "run", "--rm", "--userns=keep-id:uid=1000,gid=1000",
            "--http-proxy=false",
            "-v", f"{CONFIG}/{settings}:{dest}/opencode.jsonc:ro",
            "-v", f"{CONFIG}/AGENTS.md:{dest}/AGENTS.md:ro",
            "-v", f"{CONFIG}/agents:{dest}/agents:ro",
            "-v", f"{CONFIG}/container/plugins:{dest}/plugins:ro",
            "-v", f"{CONFIG}/container/skills:{dest}/skills:ro",
            "-v", f"{self.root}/data:/home/vscode/.local/share/opencode:rw",
        ]
        if tty:
            expected.append("-it")
        if project:
            expected.extend(["-v", f"{self.projects}/{project}:/workspace:rw",
                             "-v", f"{CONFIG}/container/factory-git.py:/opt/factory-git.py:ro",
                             "-e", f"FACTORY_PROJECT={project}", "-w", "/workspace",
                             IMAGE, "bash", "-ec"])
            script = runs[0][len(expected)]
            self.assertEqual(script.split(), [
                "python3", "-I", "/opt/factory-git.py", "checkpoint",
                "exec", "opencode", "--standalone", '"$@"',
            ])
            prefix = [*expected, script, "launch"]
        else:
            prefix = [*expected, "-w", "/home/vscode", IMAGE, "opencode", "--standalone"]
        self.assertEqual(runs[0][:len(prefix)], prefix)
        actual = runs[0][len(prefix):]
        if project:
            model = ("openai/gpt-6.3-astra" if openai
                     else "openrouter/deepseek/deepseek-v4.1-flash-1214")
            self.assertIn("--model", actual)
            index = actual.index("--model")
            self.assertEqual(actual[index:index + 2], ["--model", model])
            del actual[index:index + 2]
        self.assertEqual(actual, command)

    def test_setup_and_roles(self):
        self.check_run(self.invoke("setup"), ["auth", "login", "openrouter"])
        self.check_run(
            self.invoke("--profile", "openai", "setup"),
            ["auth", "login", "openai", "--method", "chatgpt-headless"], openai=True,
        )
        for path, model in (
            ("profiles/openrouter.jsonc", "openrouter/deepseek/deepseek-v4.1-flash-1214"),
            ("profiles/openai.jsonc", "openai/gpt-6.3-astra"),
        ):
            settings = json.loads((CONFIG / path).read_text())
            self.assertEqual(settings["model"], model)
            self.assertEqual(settings["default_agent"], "TechLead")
            self.assertEqual(settings["tool_output"], {"max_bytes": 51200, "max_lines": 2000})
            self.assertEqual(settings["update"], "disable")
            self.assertIn({"action": "shell", "resource": "git push *", "effect": "deny"},
                          settings["permissions"])
            self.assertNotIn("agent", settings)
        dev = json.loads((CONFIG / "opencode.jsonc").read_text())
        self.assertNotIn("policies", dev)
        self.assertNotIn("permissions", dev)
        self.assertNotIn("plugin", dev)
        for role in ("TechLead", "Architect", "Engineer", "Utility Engineer", "QA"):
            text = (CONFIG / "agents" / f"{role}.md").read_text()
            self.assertNotRegex(text, r"(?m)^model:")

    def test_missing_assets_stop_before_podman(self):
        config = self.home / "copy"
        launcher = config / "bin/autoopencode"
        launcher.parent.mkdir(parents=True)
        shutil.copy2(LAUNCHER, launcher)
        shutil.copy2(CONFIG / "AGENTS.md", config)
        for folder in ("agents", "profiles", "container"):
            shutil.copytree(CONFIG / folder, config / folder)
        for asset in ("plugins/secret-guard/index.js", "plugins/secret-guard/package.json",
                      "skills/bash-context-guard/SKILL.md", "plugins", "skills"):
            with self.subTest(asset=asset):
                path = config / "container" / asset
                saved = path.rename(config / "missing")
                try:
                    self.assertEqual(self.invoke("setup", launcher=launcher, success=False), [])
                    self.assertFalse(self.root.exists())
                finally:
                    saved.rename(path)
        self.assertIn("run", [c[0] for c in self.invoke("setup", launcher=launcher)])
        (config / "container/factory-git.py").rename(config / "missing")
        self.assertEqual(self.invoke("new", "one", launcher=launcher, success=False), [])
        self.assertIn("run", [c[0] for c in self.invoke("setup", launcher=launcher)])

    def test_doctor(self):
        self.assertEqual(self.invoke("doctor", success=False), [])
        self.assertFalse(self.root.exists())
        self.invoke("setup")
        command = ["auth", "list", "--format", "json"]
        self.check_run(self.invoke("doctor"), command, tty=False)
        self.check_run(self.invoke("--profile", "openai", "doctor", success=False),
                       command, openai=True, tty=False)
        for auth in ('[{"id":"openrouter","connections":[]}]', "fake-secret"):
            self.env["AUTH"] = auth
            self.invoke("doctor", success=False)
        for failure in ("info", "image"):
            self.env["FAIL"] = failure
            calls = self.invoke("doctor", success=False)
            self.assertEqual([c[0] for c in calls], ["info"] if failure == "info"
                             else ["info", "image"])

    def test_doctor_ignores_caller_modules(self):
        self.invoke("setup")
        (self.source / "json.py").touch()
        self.invoke("doctor")

    def test_resume_and_literal_prompt(self):
        self.check_run(self.invoke("new", "one"), ["mini"], "one")
        marker = self.projects / "one/marker"
        marker.write_text("persistent")
        prompt = """test "quotes" 'single' $HOME $(pwd) * ;\nnext line"""
        calls = self.invoke("--profile", "openai", "resume", "one", "run", prompt)
        self.check_run(calls, ["run", "--auto", prompt], "one", openai=True, tty=False)
        self.assertEqual(marker.read_text(), "persistent")

    def test_offline_status_is_read_only(self):
        del self.env["AUTH"]
        project = self.projects / "one"
        project.mkdir(parents=True)
        git = self.home / "git"
        git.symlink_to(self.home / "podman")
        (project / "json.py").write_text("raise RuntimeError('project code ran')")
        self.env["PYTHONPATH"] = str(project)
        self.assertEqual(self.invoke("status", "one"), [])
        self.assertIn("No saved factory state", self.output)
        metadata = project / ".factory"
        self.assertFalse(metadata.exists())
        metadata.mkdir()
        state = metadata / "state.json"
        record = {
            "version": 1, "project": "one", "timestamp": 1234567890,
            "phase": "qa", "gate": "oc-test", "outcome": "running",
            "checkpoint": "a" * 40, "head": None, "delivery": None,
        }
        state.write_text(json.dumps(record))
        (metadata / "report.md").write_text("fake-secret")
        before = {p: p.stat().st_mtime_ns for p in project.rglob("*")}
        self.assertEqual(self.invoke("status", "one"), [])
        for fact in ("Phase: qa", "Gate: oc-test", "Outcome: running", record["checkpoint"]):
            self.assertIn(fact, self.output)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in project.rglob("*")})
        state.write_text(json.dumps(dict(record, phase="fake-secret")))
        self.assertEqual(self.invoke("status", "one", success=False), [])
        self.assertFalse(self.root.exists())

    def test_invalid_input_has_no_side_effects(self):
        for args in (
            (), ("unknown",), ("--profile", "bad", "setup"), ("setup", "run"),
            ("new",), ("new", "../escape"), ("new", "/tmp"), ("new", "a/b"),
            ("new", ".."), ("new", "-flag"), ("new", "a", "run", "--help"),
            ("clone", "http://example.invalid/a"), ("clone", "https://user@example.invalid/a"),
            ("clone", URL + "?token=fake-secret"), ("resume", "missing"),
            ("status",), ("status", "../escape"), ("status", "missing"),
            ("status", "one", "run", "prompt"),
        ):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(*args, success=False), [])
                self.assertFalse(self.root.exists())
                self.assertFalse(self.projects.exists())

    def test_collisions_and_symlinks(self):
        self.invoke("new", "one")
        (self.projects / "link").symlink_to(self.source)
        (self.projects / "dangling").symlink_to(self.home / "absent")
        for args in (("new", "one"), ("resume", "link"), ("new", "dangling"),
                     ("status", "link"), ("status", "dangling"),
                     ("clone", URL, "one"), ("from", self.source, "one")):
            self.assertEqual(self.invoke(*args, success=False), [])
        self.projects.rename(self.root / "saved")
        self.projects.symlink_to(self.source)
        self.assertEqual(self.invoke("new", "escape", success=False), [])
        self.assertFalse((self.source / "escape").exists())

    def git(self, repo, *args):
        return subprocess.check_output(
            [GIT, "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
             *args], cwd=repo, env=self.env, timeout=5, stdin=subprocess.DEVNULL,
        )

    def test_independent_imports(self):
        self.git(self.source, "init", "-q")
        tracked = self.source / "tracked"
        tracked.write_text("committed")
        self.git(self.source, "add", "tracked")
        self.git(self.source, "commit", "-qm", "fixture")
        tracked.write_text("dirty")
        (self.source / "extra").touch()
        head = self.git(self.source, "rev-parse", "HEAD")
        for args, name in (
            (("from", self.source, "local"), "local"),
            (("clone", URL), "sample"), (("clone", URL, "alias"), "alias"),
        ):
            calls = self.invoke(*args)
            imports = [c for c in calls if c[0] == "run" and c[-2] == "import"]
            self.assertEqual(len(imports), 1)
            command = imports[0]
            local = args[0] == "from"
            self.assertEqual(command[-1], "/source" if local else URL)
            mounts = [command[i + 1] for i, v in enumerate(command) if v == "-v"]
            self.assertEqual(len(mounts), 2 if local else 1)
            if local:
                self.assertIn("--network=none", command)
                self.assertIn(f"{self.source}/.git:/source:ro", mounts)
            self.check_run(calls[calls.index(command) + 1:], ["mini"], name)
            project = self.projects / name
            self.assertEqual(self.git(project, "rev-parse", "HEAD"), head)
            self.assertEqual(self.git(project, "remote"), b"")
            self.assertEqual((project / "tracked").read_text(), "committed")
            self.assertFalse((project / "extra").exists())
            objects = project / ".git/objects"
            self.assertFalse((objects / "info/alternates").exists())
            for path in objects.rglob("*"):
                if path.is_file():
                    self.assertEqual(path.stat().st_nlink, 1)
        self.assertEqual(tracked.read_text(), "dirty")

    def test_failed_import_never_launches(self):
        for args in (("from", self.source, "bad"), ("clone", URL, "bad")):
            calls = self.invoke(*args, success=False)
            runs = [call[-2] for call in calls if call[0] == "run"]
            self.assertEqual(runs, ["import"] if args[0] == "clone" else [])
            self.assertFalse((self.projects / "bad").exists())


class ProfileTests(unittest.TestCase):
    def test_permissions_and_precedence(self):
        profiles = []
        for provider in ("openrouter", "openai"):
            settings = json.loads((CONFIG / f"profiles/{provider}.jsonc").read_text())
            self.assertEqual(settings["policies"], [
                {"action": "provider.use", "resource": "*", "effect": "deny"},
                {"action": "provider.use", "resource": provider, "effect": "allow"},
            ])
            profiles.append(settings["permissions"])
        self.assertEqual(*profiles)

        # Check last-match ordering for the profiles' simple wildcard rules.
        def effect(action, resource):
            return next((rule["effect"] for rule in reversed(profiles[0])
                         if rule["action"] == action and fnmatchcase(resource, rule["resource"])), None)

        for path in (".env", "app/.env.local", ".env.example.bak", ".ssh/id_rsa",
                     "server.pem", "server.key", "credentials.json", "auth.json",
                     "/home/vscode/.local/share/opencode/.env.example"):
            with self.subTest(path=path):
                self.assertEqual(effect("read", path), "deny")
                self.assertEqual(effect("shell", f"cat {path}"), "deny")
        for path in (".env.example", "app/.env.example"):
            self.assertEqual(effect("read", path), "allow")
            self.assertEqual(effect("shell", f"cat {path}"), "allow")
        for command in ("git push origin main", "git -C app push origin main"):
            self.assertEqual(effect("shell", command), "deny")
