import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from fnmatch import fnmatchcase
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1]
LAUNCHER = CONFIG / "bin/autoopencode"
URL = "https://example.invalid/team/sample.git"
GIT = shutil.which("git", path=os.defpath)
IMAGE = "opencode-automation-base"
LABEL = "org.opencode.factory.input-fingerprint.v1"
IMAGE_ID = "a" * 64
OTHER_ID = "b" * 64

PODMAN = """#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path

args = sys.argv[1:]
home = Path(os.environ["HOME"])
state_path = home / "image.json"
state = json.loads(state_path.read_text()) if state_path.exists() else {"tag": None, "images": {}}
with (home / "calls").open("a") as log:
    print(json.dumps(args), file=log)
if args[0] == os.getenv("FAIL"):
    if args[0] in ("info", "image"):
        print("fake-secret", file=sys.stderr)
    sys.exit(125)
if args[:2] == ["image", "exists"]:
    assert args[2] == "opencode-automation-base"
    sys.exit(state["tag"] is None)
if args[:2] == ["image", "inspect"]:
    image = state["tag"] if args[2] == "opencode-automation-base" else args[2]
    if os.getenv("INSPECT_ERROR") or image not in state["images"]:
        print("fake-secret", file=sys.stderr)
        sys.exit(125)
    report = {"Id": os.getenv("INSPECT_ID", image), "Labels": state["images"][image]}
    print(os.getenv("INSPECT_OUTPUT", json.dumps([report])))
    if os.getenv("RETAG") == "inspect":
        state["tag"] = "b" * 64
        state["images"][state["tag"]] = {}
        state_path.write_text(json.dumps(state))
    sys.exit()
if args[0] == "build":
    iid = Path(args[args.index("--iidfile") + 1])
    assert os.fstat(0).st_mode & 0o777 == iid.stat().st_mode & 0o777 == 0o600
    edit = os.getenv("EDIT_DURING_BUILD")
    if edit:
        Path(edit).write_text("edited while building")
    with (home / "build.tar").open("wb") as context:
        shutil.copyfileobj(sys.stdin.buffer, context)
    if os.getenv("BUILD_ERROR"):
        sys.exit(125)
    label, value = args[args.index("--label") + 1].split("=", 1)
    image = "a" * 64
    state["tag"] = image
    state["images"][image] = {label: os.getenv("BUILT_FINGERPRINT", value)}
    if os.getenv("RETAG") == "build":
        state["tag"] = "b" * 64
        state["images"][state["tag"]] = {}
    state_path.write_text(json.dumps(state))
    iid.write_text(os.getenv("BUILD_IID", "sha256:" + image) + "\\n")
    sys.exit()
if args[0] == "run":
    assert "--pull=never" in args
    assert not list(Path(os.environ["TMPDIR"]).iterdir())
    image = args[args.index("-w") + 2]
    if image not in state["images"] or os.getenv("RUN_ERROR"):
        sys.exit(125)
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
        self.state = self.home / "image.json"
        self.temp = self.home / "tmp"
        self.temp.mkdir()
        self.source = self.home / "source"
        self.source.mkdir()
        path = self.home / "podman"
        path.write_text(PODMAN)
        path.chmod(0o700)
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.home}:{os.defpath}",
            "TMPDIR": str(self.temp),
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
        self.error = result.stderr
        self.assertEqual(list(self.temp.iterdir()), [])
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def copy_launcher(self, *, assets=True, inputs=True):
        config = self.home / "copy"
        launcher = config / "bin/autoopencode"
        launcher.parent.mkdir(parents=True)
        shutil.copy2(LAUNCHER, launcher)
        if assets:
            shutil.copy2(CONFIG / "AGENTS.md", config)
            for folder in ("agents", "profiles", "container"):
                shutil.copytree(CONFIG / folder, config / folder)
        if inputs:
            shutil.copy2(CONFIG / "Dockerfile", config)
            shutil.copytree(CONFIG / "scripts", config / "scripts")
        return config, launcher

    def check_run(self, calls, command, project=None, openai=False, tty=True):
        runs = [args for args in calls if args[0] == "run"]
        self.assertEqual(len(runs), 1)
        dest = "/home/vscode/.config/opencode"
        settings = f"profiles/{'openai' if openai else 'openrouter'}.jsonc"
        expected = [
            "run", "--rm", "--userns=keep-id:uid=1000,gid=1000",
            "--http-proxy=false", "--pull=never",
            "-e", "OPENCODE_CONFIG_PROJECT_DISABLE=1",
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
                             IMAGE_ID, "bash", "-ec"])
            script = runs[0][len(expected)]
            self.assertEqual(script.split(), [
                "python3", "-I", "/opt/factory-git.py", "checkpoint",
                "exec", "opencode", "--standalone", '"$@"',
            ])
            prefix = [*expected, script, "launch"]
        else:
            prefix = [*expected, "-w", "/home/vscode", IMAGE_ID, "opencode", "--standalone"]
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
        self.env["RETAG"] = "build"
        calls = self.invoke("setup")
        self.assertEqual([call[0] for call in calls], ["image", "build", "image", "run"])
        self.assertEqual(calls[2], ["image", "inspect", IMAGE_ID])
        self.assertEqual(json.loads(self.state.read_text())["tag"], OTHER_ID)
        self.check_run(calls, ["auth", "login", "openrouter"])
        del self.env["RETAG"]
        self.invoke("rebuild")
        self.env["RETAG"] = "inspect"
        calls = self.invoke("--profile", "openai", "setup")
        self.assertEqual(calls[:2], [["image", "exists", IMAGE], ["image", "inspect", IMAGE]])
        self.check_run(
            calls, ["auth", "login", "openai", "--method", "chatgpt-headless"], openai=True,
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
            self.assertNotIn("agent", settings)
        dev = json.loads((CONFIG / "opencode.jsonc").read_text())
        self.assertNotIn("policies", dev)
        self.assertNotIn("permissions", dev)
        self.assertNotIn("plugin", dev)
        for role in ("TechLead", "Architect", "Engineer", "Utility Engineer", "QA"):
            text = (CONFIG / "agents" / f"{role}.md").read_text()
            self.assertNotRegex(text, r"(?m)^model:")

    def test_missing_assets_stop_before_podman(self):
        config, launcher = self.copy_launcher()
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
        self.state.unlink()
        self.assertEqual(
            self.invoke("doctor", success=False), [["info"], ["image", "exists", IMAGE]],
        )
        self.assertIn("run autoopencode setup", self.error)
        self.invoke("rebuild")
        command = ["auth", "list", "--format", "json"]
        self.env["RETAG"] = "inspect"
        calls = self.invoke("doctor")
        self.assertEqual(calls[:3], [["info"], ["image", "exists", IMAGE], ["image", "inspect", IMAGE]])
        self.check_run(calls, command, tty=False)
        del self.env["RETAG"]
        self.invoke("rebuild")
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

    def test_unmarked_and_stale_stop_before_project_work(self):
        self.invoke("setup")
        self.git(self.source, "init", "-q")
        (self.projects / "existing").mkdir()
        for labels, diagnostic in (
            (None, "Unmarked factory image"), ({LABEL: "0" * 64}, "Stale factory image"),
        ):
            self.state.write_text(json.dumps({"tag": IMAGE_ID, "images": {IMAGE_ID: labels}}))
            for args in (
                ("doctor",), ("setup",), ("new", "one"), ("from", self.source, "one"),
                ("clone", URL, "one"), ("resume", "existing"),
            ):
                with self.subTest(labels=labels, args=args):
                    calls = self.invoke(*args, success=False)
                    image_checks = [["image", "exists", IMAGE], ["image", "inspect", IMAGE]]
                    self.assertEqual(calls, [["info"], *image_checks] if args[0] == "doctor" else image_checks)
                    self.assertIn(f"{diagnostic}; run autoopencode rebuild", self.error)
                    self.assertEqual(list(self.projects.iterdir()), [self.projects / "existing"])

    def test_podman_errors_do_not_trigger_build_or_project_work(self):
        self.invoke("setup")
        for key, value in (
            ("FAIL", "image"), ("INSPECT_ERROR", "1"), ("INSPECT_OUTPUT", "fake-secret"),
            ("INSPECT_OUTPUT", '[{"Id":"fake-secret"}]'),
            ("INSPECT_OUTPUT", json.dumps([{"Id": IMAGE_ID, "Labels": {LABEL: 42}}])),
        ):
            with self.subTest(key=key, value=value):
                self.env[key] = value
                calls = self.invoke("clone", URL, success=False)
                del self.env[key]
                expected = [["image", "exists", IMAGE]]
                if key != "FAIL":
                    expected.append(["image", "inspect", IMAGE])
                self.assertEqual(calls, expected)
                self.assertIn("check Podman", self.error)
                self.assertNotIn("rebuild", self.error)
                self.assertEqual(list(self.projects.iterdir()), [])
        self.env["RUN_ERROR"] = "1"
        calls = self.invoke("doctor", success=False)
        self.assertEqual([call[0] for call in calls], ["info", "image", "image", "run"])
        self.assertEqual(calls[-1][calls[-1].index("-w") + 2], IMAGE_ID)
        self.assertIn("Cannot run the verified factory image", self.error)

    def test_rebuild_uses_only_snapshotted_inputs_without_configuration(self):
        config, launcher = self.copy_launcher(assets=False)
        del self.env["AUTH"]
        (config / "auth.json").write_text("fake-secret")
        (config / "profiles").mkdir()
        (config / "profiles/openrouter.jsonc").write_text("fake-secret")
        self.env["OPENCODE_VERSION"] = "v2.6.7"
        build, inspect = self.invoke("rebuild", launcher=launcher)
        label = build[build.index("--label") + 1]
        iid = build[build.index("--iidfile") + 1]
        self.assertRegex(label, rf"^{LABEL}=[0-9a-f]{{64}}$")
        self.assertEqual(build, [
            "build", "--build-arg", "OPENCODE_VERSION=v2.6.7",
            "--label", label, "--iidfile", iid, "-t", IMAGE, "-",
        ])
        self.assertEqual(inspect, ["image", "inspect", IMAGE_ID])
        self.assertFalse(Path(iid).exists())
        self.assertFalse(self.root.exists())
        self.assertFalse(self.projects.exists())
        with tarfile.open(self.home / "build.tar") as archive:
            scripts = sorted(p.relative_to(config).as_posix() for p in (config / "scripts").iterdir())
            self.assertEqual(archive.getnames(), ["Dockerfile", "scripts", *scripts])
            for member in archive:
                self.assertEqual((member.uid, member.gid, member.mtime), (0, 0, 0))
                original = config / member.name
                self.assertEqual(member.mode, original.stat().st_mode & 0o7777)
                if member.isfile():
                    source = archive.extractfile(member)
                    assert source is not None
                    with source:
                        self.assertEqual(source.read(), original.read_bytes())
        previous = self.state.read_bytes()
        self.env["BUILD_ERROR"] = "1"
        calls = self.invoke("rebuild", launcher=launcher, success=False)
        self.assertEqual([call[0] for call in calls], ["build"])
        self.assertIn("Podman image build failed", self.error)
        self.assertEqual(self.state.read_bytes(), previous)

    def test_first_build_errors_prevent_launch(self):
        for key, value, commands in (
            ("BUILD_ERROR", "1", ["image", "build"]),
            ("BUILD_IID", "fake-secret", ["image", "build"]),
            ("BUILT_FINGERPRINT", "0" * 64, ["image", "build", "image"]),
            ("INSPECT_ID", OTHER_ID, ["image", "build", "image"]),
        ):
            with self.subTest(key=key):
                self.state.unlink(missing_ok=True)
                self.env[key] = value
                calls = self.invoke("new", "one", success=False)
                del self.env[key]
                self.assertEqual([call[0] for call in calls], commands)
                self.assertEqual(list(self.projects.iterdir()), [])

    def test_local_input_changes_affect_freshness(self):
        config, launcher = self.copy_launcher()
        self.invoke("setup", launcher=launcher)
        dockerfile = config / "Dockerfile"
        script = config / "scripts/oc-lint"
        original = script.read_bytes()
        dockerfile_bytes = dockerfile.read_bytes()
        mode = script.stat().st_mode

        def stale():
            calls = self.invoke("doctor", launcher=launcher, success=False)
            self.assertEqual(calls[-1], ["image", "inspect", IMAGE])
            self.assertIn("Stale factory image", self.error)

        dockerfile.write_bytes(dockerfile_bytes + b"\n")
        stale()
        dockerfile.write_bytes(dockerfile_bytes)
        script.write_bytes(original + b"\n")
        stale()
        script.write_bytes(original)
        script.chmod(mode ^ 0o100)
        stale()
        script.chmod(mode)
        extra = config / "scripts/extra"
        script.rename(extra)
        stale()
        extra.rename(script)
        extra.touch()
        stale()
        extra.unlink()
        script.unlink()
        stale()
        script.write_bytes(original)
        script.chmod(mode)
        self.env["OPENCODE_VERSION"] = "v2.6.7"
        stale()
        del self.env["OPENCODE_VERSION"]

        (config / "unrelated").touch()
        (config / "AGENTS.md").write_text("changed")
        os.utime(dockerfile, (2, 2))
        os.utime(script, (1, 1))
        self.assertEqual(self.invoke("doctor", launcher=launcher)[-1][0], "run")

    def test_build_reads_original_snapshot_after_checkout_edit(self):
        config, launcher = self.copy_launcher()
        script = config / "scripts/oc-lint"
        before = script.read_bytes()
        self.env["EDIT_DURING_BUILD"] = str(script)
        self.invoke("setup", launcher=launcher)
        with tarfile.open(self.home / "build.tar") as archive:
            source = archive.extractfile("scripts/oc-lint")
            assert source is not None
            with source:
                self.assertEqual(source.read(), before)
        self.invoke("doctor", launcher=launcher, success=False)
        self.assertIn("Stale factory image", self.error)

    def test_unsupported_or_unreadable_inputs_stop_before_podman(self):
        config, launcher = self.copy_launcher(assets=False)
        extra = config / "scripts/extra"
        extra.symlink_to(config / "Dockerfile")
        self.assertEqual(self.invoke("rebuild", launcher=launcher, success=False), [])
        self.assertIn("Cannot snapshot image inputs", self.error)
        extra.unlink()
        os.mkfifo(extra)
        self.assertEqual(self.invoke("rebuild", launcher=launcher, success=False), [])
        extra.unlink()
        extra.touch(mode=0)
        self.assertEqual(self.invoke("rebuild", launcher=launcher, success=False), [])
        extra.unlink()
        (config / "Dockerfile").unlink()
        self.assertEqual(self.invoke("rebuild", launcher=launcher, success=False), [])

    def test_resume_and_literal_prompt(self):
        calls = self.invoke("new", "one")
        self.assertEqual([call[0] for call in calls], ["image", "build", "image", "run"])
        self.assertEqual(calls[2], ["image", "inspect", IMAGE_ID])
        self.check_run(calls, ["mini", "--agent", "TechLead"], "one")
        marker = self.projects / "one/marker"
        marker.write_text("persistent")
        prompt = """test "quotes" 'single' $HOME $(pwd) * ;\nnext line"""
        self.env["RETAG"] = "inspect"
        calls = self.invoke("--profile", "openai", "resume", "one", "run", prompt)
        self.assertEqual(calls[:2], [["image", "exists", IMAGE], ["image", "inspect", IMAGE]])
        self.check_run(calls, ["run", "--auto", "--agent", "TechLead", prompt],
                       "one", openai=True, tty=False)
        self.assertEqual(marker.read_text(), "persistent")

    def test_offline_status_is_read_only(self):
        _, launcher = self.copy_launcher(inputs=False)
        del self.env["AUTH"]
        project = self.projects / "one"
        project.mkdir(parents=True)
        git = self.home / "git"
        (self.home / "podman").rename(git)
        for tool in ("bash", "dirname", "realpath", "python3"):
            (self.home / tool).symlink_to(shutil.which(tool, path=os.defpath))
        self.env["PATH"] = str(self.home)
        (project / "json.py").write_text("raise RuntimeError('project code ran')")
        self.env["PYTHONPATH"] = str(project)
        self.assertEqual(self.invoke("status", "one", launcher=launcher), [])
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
        self.assertEqual(self.invoke("status", "one", launcher=launcher), [])
        for fact in ("Phase: qa", "Gate: oc-test", "Outcome: running", record["checkpoint"]):
            self.assertIn(fact, self.output)
        self.assertNotIn("Approved tree:", self.output)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in project.rglob("*")})
        delivery = "b" * 40
        for phase, outcome, head in (("qa", "pending", None), ("delivered", "delivered", delivery)):
            with self.subTest(version=1, outcome=outcome):
                published = dict(record, phase=phase, gate="publication",
                                 outcome=outcome, head=head, delivery=delivery)
                state.write_text(json.dumps(published))
                self.assertEqual(self.invoke("status", "one", launcher=launcher), [])
                for fact in (f"Phase: {phase}", "Gate: publication", f"Outcome: {outcome}",
                             f"Delivery: {delivery}"):
                    self.assertIn(fact, self.output)
                self.assertNotIn("Approved tree:", self.output)
        approved = dict(record, version=2, gate="none", outcome="in_progress",
                        approval={"branch": "refs/heads/main", "tree": "c" * 40,
                                  "paths_sha256": "d" * 64})
        state.write_text(json.dumps(approved))
        self.assertEqual(self.invoke("status", "one", launcher=launcher), [])
        self.assertIn(f"Approved tree: {approved['approval']['tree']}", self.output)
        state.write_text(json.dumps(dict(record, phase="fake-secret")))
        self.assertEqual(self.invoke("status", "one", success=False, launcher=launcher), [])
        self.assertFalse(self.root.exists())

    def test_profile_verification_rejects_policy_drift_before_podman(self):
        config, launcher = self.copy_launcher()
        for provider in ("openrouter", "openai"):
            path = config / "profiles" / f"{provider}.jsonc"
            original = json.loads(path.read_text())
            policies = original["policies"]
            for name, changes in (
                ("missing", {"policies": policies[:-1]}),
                ("extra", {"policies": [*policies, policies[-1]]}),
                ("reordered", {"policies": [*policies[:2], policies[3], policies[2], *policies[4:]]}),
                ("wrong provider", {"model": "other/" + original["model"]}),
                ("legacy providers", {"enabled_providers": [provider]}),
                ("experimental", {"experimental": {}}),
            ):
                with self.subTest(provider=provider, change=name):
                    path.write_text(json.dumps({**original, **changes}))
                    self.assertEqual(self.invoke("--profile", provider, "setup",
                                                 success=False, launcher=launcher), [])
                    self.assertIn("Invalid factory profile", self.error)
                    self.assertFalse(self.root.exists())

    def test_invalid_input_has_no_side_effects(self):
        for args in (
            (), ("unknown",), ("--profile", "bad", "setup"), ("setup", "run"),
            ("rebuild", "extra"),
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
            self.invoke("rebuild")
            self.env["RETAG"] = "inspect"
            calls = self.invoke(*args)
            del self.env["RETAG"]
            self.assertEqual(calls[:2], [["image", "exists", IMAGE], ["image", "inspect", IMAGE]])
            imports = [c for c in calls if c[0] == "run" and c[-2] == "import"]
            self.assertEqual(len(imports), 1)
            command = imports[0]
            self.assertEqual(command[command.index("-w") + 2], IMAGE_ID)
            local = args[0] == "from"
            self.assertEqual(command[-1], "/source" if local else URL)
            mounts = [command[i + 1] for i, v in enumerate(command) if v == "-v"]
            self.assertEqual(len(mounts), 2 if local else 1)
            if local:
                self.assertIn("--network=none", command)
                self.assertIn(f"{self.source}/.git:/source:ro", mounts)
            self.check_run(calls[calls.index(command) + 1:], ["mini", "--agent", "TechLead"], name)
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
        profiles, policy_tails = [], []
        for provider in ("openrouter", "openai"):
            settings = json.loads((CONFIG / f"profiles/{provider}.jsonc").read_text())
            self.assertEqual(settings["policies"][:2], [
                {"action": "provider.use", "resource": "*", "effect": "deny"},
                {"action": "provider.use", "resource": provider, "effect": "allow"},
            ])
            self.assertEqual(settings["instructions"], ["/workspace/AGENTS.md"])
            self.assertIs(settings["formatter"], False)
            self.assertIs(settings["snapshots"], False)
            self.assertEqual(settings["agents"], {"build": {"disabled": True},
                                                  "plan": {"disabled": True}})
            profiles.append(settings["permissions"])
            policy_tails.append(settings["policies"][2:])
        self.assertEqual(*profiles)
        self.assertEqual(*policy_tails)

        # Check last-match ordering for the profiles' simple wildcard rules.
        def effect(rules, action, resource):
            return next((rule["effect"] for rule in reversed(rules)
                         if rule["action"] == action and fnmatchcase(resource, rule["resource"])), None)

        for path in (".env", "app/.env.local", ".env.example.bak", ".ssh/id_rsa",
                     "server.pem", "server.key", "credentials.json", "auth.json",
                     "/home/vscode/.local/share/opencode/.env.example"):
            with self.subTest(path=path):
                self.assertEqual(effect(profiles[0], "read", path), "deny")
                self.assertEqual(effect(profiles[0], "shell", f"cat {path}"), "deny")
        for path in (".env.example", "app/.env.example"):
            self.assertEqual(effect(profiles[0], "read", path), "allow")
            self.assertEqual(effect(profiles[0], "shell", f"cat {path}"), "allow")
        self.assertEqual(effect(profiles[0], "execute", "anything"), "deny")
        for resource in (
            "shell:git push origin main", "shell:git -C app push origin main",
            "edit:.factory/state.json", "edit:app/.factory/report.md",
            "edit:.git/config", "edit:app/.git/config", "edit:.opencode",
            "edit:app/.opencode/agents/QA.md", "edit:app/opencode.json", "edit:cli.jsonc",
            "external_directory:/outside", "execute:anything", "browser_open:example.invalid",
            "opencode_list_mcp_resources:all", "opencode_read_mcp_resource:fixture",
        ):
            with self.subTest(resource=resource):
                self.assertEqual(effect(policy_tails[0], "tool.use", resource), "deny")
        self.assertIsNone(effect(policy_tails[0], "tool.use", "edit:tests/.env.example"))
        self.assertEqual(effect(policy_tails[0], "mcp.use", "fixture"), "deny")
        guard = "/home/vscode/.config/opencode/plugins/secret-guard"
        self.assertEqual(effect(policy_tails[0], "plugin.use", guard), "allow")
        self.assertEqual(effect(policy_tails[0], "plugin.use", guard + "-lookalike"), "deny")
