import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1] / "container/factory-git.py"
REF = "refs/checkpoints/sample"

# Run the helper in isolation. Map the container mount to the disposable cwd
# and inject a competing writer immediately before a real Git ref update.
DRIVER = """
import os, runpy, sys, subprocess
from pathlib import Path
sys.argv.pop(0)
main = runpy.run_path(sys.argv[0])["main"]
module = main.__globals__
module["ROOT"] = Path.cwd()
module["META"] = Path.cwd() / ".git"
module["GATE_DIR"] = Path.cwd().parent / "scripts"
module["TEMP_PARENT"] = Path.cwd().parent
if os.getenv("FAIL_LANDLOCK"):
    module["PR_SET_NO_NEW_PRIVS"] = 0  # Invalid prctl option; the child must stop.
git = module["git"]
def observed(*args, **kwargs):
    with open("../operations", "a") as log:
        print(args[0], file=log)
    if args[:2] == ("update-ref", "--no-deref") and args[2] == os.getenv("RACE"):
        git("update-ref", args[2], os.environ["WINNER"])
    result = git(*args, **kwargs)
    if args[:3] == ("update-ref", "--no-deref", os.getenv("INTERRUPT")):
        raise OSError("interrupted after ref update")
    if args == ("rev-parse", "--show-toplevel"):
        assert result == os.fsencode(Path.cwd()) + b"\\n"
        return b"/workspace\\n"
    return result
module["git"] = observed
run = subprocess.run
def interrupt_gate(command, **kwargs):
    gate = Path(command[0]).name
    if "cwd" in kwargs and gate in ("oc-bootstrap", *module["GATES"]):
        project = Path.cwd()
        env = kwargs["env"]
        assert not kwargs["cwd"].is_relative_to(project)
        assert not Path(env["OC_VALIDATION_SCRATCH"]).is_relative_to(project)
        assert set(env).isdisjoint(("PYTHONPATH", "UV_PROJECT_ENVIRONMENT", "VIRTUAL_ENV"))
        kwargs["env"] = {
            **env, **{key: os.environ[key]
                      for key in ("FAIL", "MUTATE", "NEEDS", "PROBE", "BOUNDARY",
                                  "EXTERNAL_REQUIREMENT")
                      if key in os.environ},
        }
        if gate != "oc-bootstrap":
            with (project.parent / "gates").open("a") as log:
                print(gate, file=log)
        if os.getenv("BOUNDARY"):
            path = project / "other"
            with path.open() as live:
                os.set_inheritable(live.fileno(), True)
                kwargs["env"]["LIVE_FD"] = str(live.fileno())
                return run(command, **kwargs)
    result = run(command, **kwargs)
    if gate == "oc-test" and os.getenv("LIVE_MUTATE"):
        Path("task").write_text("live change during validation")
    if gate == os.getenv("STOP_AFTER_GATE"):
        sys.exit("interrupted before recording gate result")
    return result
subprocess.run = interrupt_gate
try:
    main()
except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
    sys.exit(str(error))
"""

GATE = """#!/usr/bin/env python3
import os, sys
from pathlib import Path
gate = Path(sys.argv[0]).name
print("private gate output", file=sys.stderr)
if os.getenv("BOUNDARY"):
    for location in os.environ["BOUNDARY"].split(os.pathsep):
        for operation in (Path(location).read_text, lambda: Path(location).write_text("changed")):
            try:
                operation()
            except PermissionError:
                pass
            else:
                sys.exit("access outside candidate and scratch was allowed")
    try:
        os.fstat(int(os.environ["LIVE_FD"]))
    except OSError:
        pass
    else:
        sys.exit("inherited live file descriptor is open")
    assert Path("task").read_text() == "update"
    scratch = Path(os.environ["OC_VALIDATION_SCRATCH"])
    (scratch / "probe").write_text(gate)
    assert (scratch / "probe").read_text() == gate
if gate == "oc-bootstrap" and os.getenv("EXTERNAL_REQUIREMENT"):
    from urllib.parse import unquote, urlparse
    url = Path("requirements.txt").read_text().partition(" @ ")[2].strip()
    Path(unquote(urlparse(url).path)).read_bytes()
if gate == os.getenv("FAIL"):
    sys.exit(1)
if gate == os.getenv("MUTATE"):
    Path("task").write_text("changed by validation")
if gate == "oc-test" and os.getenv("NEEDS"):
    assert Path(os.environ["NEEDS"]).is_file()
if gate == "oc-test" and os.getenv("PROBE"):
    assert Path("task").read_bytes() == b"raw\\r\\n"
    assert Path("task").stat().st_mode & 0o777 == 0o755
    assert Path("other").read_text() == "original"
    assert Path(".opencode/settings").read_text() == "tracked configuration"
    assert not Path("obsolete").exists()
    assert not Path(".git").exists() and not Path(".factory").exists()
"""


class FactoryGitTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="factory git ")).resolve()
        trash = self.home.parent / f".factory-trash-{os.getuid()}"
        trash.mkdir(mode=0o700, exist_ok=True)
        self.addCleanup(self.home.rename, trash / self.home.name)
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.scripts = self.home / "scripts"
        self.scripts.mkdir()
        self.index = self.repo / ".git/index"
        self.gates = self.home / "gates"
        self.metadata = self.repo / ".factory"
        self.state = self.metadata / "state.json"
        self.report = self.metadata / "report.md"
        self.env = {
            "PATH": f"{self.home}:{os.defpath}", "HOME": str(self.home),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "",
            "FACTORY_PROJECT": "sample",
        }
        for name in ("oc-bootstrap", "oc-precommit", "oc-test"):
            gate = self.scripts / name
            gate.write_text(GATE)
            gate.chmod(0o700)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", *args],
            cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL, timeout=5,
        )

    def baseline(self, *extra):
        self.git("init", "-q", "-b", "existing")
        for name in ("task", "other", *extra):
            (self.repo / name).write_text("original")
        self.git("add", "--", "task", "other", *extra)
        self.git("commit", "-qm", "import")
        return self.git("rev-parse", "HEAD")

    def command(self, *args, error=None, **env):
        result = subprocess.run(
            [sys.executable, "-I", "-c", DRIVER, str(HELPER), *args],
            cwd=self.repo, env={**self.env, **env}, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
        )
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        return result

    def invoke(self, *, error=None, **env):
        result = self.command("checkpoint", error=error, **env)
        if not error:
            self.assertIn(f"{REF} {self.git('rev-parse', REF).decode().strip()}", result.stderr)

    def review(self, *paths):
        return json.loads(self.command("review", "--", *paths).stdout)

    def approve(self, review, *paths, error=None):
        self.command("approve", "--branch", review["branch"], "--head", review["head"],
                     "--tree", review["tree"], "--", *paths, error=error)

    def authorize(self, *paths):
        self.command("phase", "qa")
        review = self.review(*paths)
        self.approve(review, *paths)
        return review

    def finish(self, *paths, **kwargs):
        return self.command("finish", "-m", "test: deliver", "--", *paths, **kwargs)

    def delivery_state(self):
        return (self.state.read_bytes(), self.report.read_bytes(), self.index.read_bytes(),
                self.git("rev-parse", REF), self.git("rev-parse", "HEAD"))

    def progress(self, phase, gate="none", outcome="in_progress"):
        record = json.loads(self.state.read_text())
        self.assertEqual(set(record), {
            "version", "project", "phase", "gate", "outcome", "timestamp",
            "head", "checkpoint", "delivery", "approval",
        })
        self.assertEqual(record["version"], 2)
        self.assertEqual(record["checkpoint"], self.git("rev-parse", REF).decode().strip())
        report = self.report.read_text()
        for key, value in (("phase", phase), ("gate", gate), ("outcome", outcome)):
            self.assertEqual(record[key], value)
            self.assertIn(f"{key.title()}: {value}\n", report)
        for marker in ("private gate output", "test: deliver", "private prompt"):
            self.assertNotIn(marker, report + self.state.read_text())
        return record

    def test_legacy_launch_and_interrupted_work(self):
        head = self.baseline()
        self.git("update-ref", REF, "HEAD")
        self.invoke()
        self.assertEqual(self.git("rev-parse", REF + "^"), head)
        self.assertEqual(self.progress("intake")["head"], head.decode().strip())
        for path in (self.metadata, self.state, self.report):
            self.assertEqual(path.stat().st_mode & 0o077, 0)
        for phase in ("design", "implementation"):
            self.command("phase", phase)
            self.progress(phase)
        (self.repo / "task").write_text("unfinished")
        self.invoke()
        self.progress("implementation")
        self.assertEqual(self.git("show", REF + ":task"), b"unfinished")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertFalse(self.gates.exists())

    def test_head_drift_blocks_mutation(self):
        self.baseline()
        self.invoke()
        (self.repo / "task").write_text("candidate")
        review = self.authorize("task")
        before = self.state.read_bytes(), self.report.read_bytes(), self.git("rev-parse", REF)
        self.git("commit", "--allow-empty", "-qm", "external")
        for args in (("checkpoint",), ("phase", "qa"), ("finish", "-m", "test", "--", "task")):
            self.command(*args, error="HEAD changed")
        self.command("review", "--", "task", error="HEAD changed")
        self.approve(review, "task", error="HEAD changed")
        self.assertEqual(before, (self.state.read_bytes(), self.report.read_bytes(),
                                  self.git("rev-parse", REF)))
        self.assertFalse(self.gates.exists())

    def test_interrupted_publication_requires_review(self):
        head = self.baseline()
        index = self.index.read_bytes()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        review = self.authorize("task")
        self.finish("task", INTERRUPT="refs/heads/existing", error="interrupted after ref update")
        pending = self.progress("qa", "publication", "pending")
        self.assertEqual(pending["head"], head.decode().strip())
        self.assertEqual(pending["delivery"], self.git("rev-parse", "HEAD").decode().strip())
        self.assertEqual(self.index.read_bytes(), index)
        self.invoke(error="publication pending")
        self.finish("task", error="publication pending")
        self.command("phase", "qa", error="publication pending")
        self.command("review", "--", "task", error="publication pending")
        self.approve(review, "task", error="publication pending")
        self.assertEqual(self.progress("qa", "publication", "pending"), pending)
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit", "oc-test"])

    def test_interrupted_gate_is_not_replayed(self):
        head = self.baseline()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        self.authorize("task")
        self.finish("task", STOP_AFTER_GATE="oc-precommit", error="interrupted before recording")
        self.assertIsNone(self.progress("qa", "oc-precommit", "running")["approval"])
        self.finish("task", error="delivery approval required")
        self.invoke()
        self.progress("qa", "oc-precommit", "running")
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit"])
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_invalid_state_preserves_evidence(self):
        self.baseline()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        self.authorize("task")
        checkpoint = self.git("rev-parse", REF)
        report = self.report.read_bytes()
        valid = json.loads(self.state.read_text())
        approval = valid["approval"]
        for bad in ("{", "x" * 4097, json.dumps(dict(valid, project="other")),
                    json.dumps(dict(valid, prompt="private prompt")),
                    json.dumps(dict(valid, phase="delivered")),
                    json.dumps(dict(valid, checkpoint="0" * 40)),
                    json.dumps(dict(valid, version=1)),
                    json.dumps(dict(valid, approval=dict(approval, branch="refs/heads/not valid"))),
                    json.dumps(dict(valid, approval=dict(approval, paths_sha256="A" * 64))),
                    json.dumps(dict(valid, approval=dict(approval, tree=approval["tree"][:12])))):
            with self.subTest(prefix=bad[:30]):
                self.state.write_text(bad)
                for action in ("checkpoint", "status"):
                    result = self.command(action, error="factory")
                    self.assertNotIn("private prompt", result.stdout + result.stderr)
                self.assertEqual(self.state.read_text(), bad)
                self.assertEqual(self.report.read_bytes(), report)
                self.assertEqual(self.git("rev-parse", REF), checkpoint)

    def test_linked_metadata_and_tracked_collision(self):
        self.baseline()
        self.invoke()
        for path in (self.state, self.report, self.metadata):
            with self.subTest(path=path):
                saved = path.rename(self.home / path.name)
                path.symlink_to(saved)
                self.command("status", error="unsafe")
                self.invoke(error="unsafe")
                self.assertTrue(path.is_symlink())
                path.unlink()
                saved.rename(path)
        self.git("add", "-f", "--", ".factory/report.md")
        self.invoke(error="tracked .factory collision")

    def test_unborn_branch_recovery(self):
        task = self.repo / "task"
        original = b"\x00initial\r\n\xff"
        task.write_bytes(original)
        self.invoke()
        self.assertIsNone(self.progress("intake")["head"])
        first = self.git("rev-parse", REF)
        task.write_bytes(b"bad edit")
        self.invoke()
        self.assertEqual(self.git("rev-parse", REF + "^"), first)
        self.assertEqual(self.git("show", REF + ":task"), b"bad edit")
        self.assertEqual(self.git("branch", "--list"), b"")
        self.assertFalse(self.index.exists())
        self.git("restore", "--source", REF + "^", "--worktree", "--", "task")
        self.assertEqual(task.read_bytes(), original)
        review = self.authorize("task")
        self.assertEqual(review["head"], "unborn")
        self.finish("task")
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}").decode().strip(), review["tree"])
        self.assertEqual(self.git("show", "HEAD:task"), original)
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), b"1\n")

    def test_partial_staging_preserved_and_delivery_blocked(self):
        head = self.baseline()
        task = self.repo / "task"
        task.write_text("staged")
        self.git("add", "task")
        task.write_text("unstaged")
        before = self.index.read_bytes()
        self.invoke()
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.git("show", REF + ":task"), b"unstaged")
        self.command("phase", "qa")
        self.command("review", "--", "task", error="staged changes")
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.git("show", ":task"), b"staged")
        self.assertEqual(task.read_text(), "unstaged")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertFalse(self.gates.exists())

    def test_exclusions_for_tracked_and_new_files(self):
        self.baseline(".env", "ignored", "config.txt")
        (self.repo / ".gitignore").write_text("ignored*\n")
        for name in ("ignored-new", "build/out", ".venv/bin/tool", "key.pem", "credentials.json"):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("omit")
        (self.repo / ".env.example").write_text("TOKEN=placeholder")
        (self.repo / "config.txt").write_text("password=" + "a" * 24)
        (self.repo / "notes").write_text("ghp_" + "b" * 30)
        self.invoke()
        self.assertEqual(self.git("ls-tree", "-r", "--name-only", REF).splitlines(),
                         [b".env.example", b".gitignore", b"other", b"task"])
        self.command("phase", "qa")
        for name in ("config.txt", "notes"):
            self.command("review", "--", name, error="possible credential")
        self.command("review", "--", "ignored", error="ignored delivery path")
        self.assertFalse(self.gates.exists())

    def test_unsafe_paths(self):
        self.baseline()
        for name in (".", "../task", "/task", "*.py", ":(glob)task", ".git/config", ".env"):
            with self.subTest(name=name):
                self.command("review", "--", name, error="literal project-relative")
                self.finish(name, error="literal project-relative")
        (self.repo / "outside").symlink_to(self.home / "gates")
        self.invoke(error="path escapes")
        (self.repo / "nested/.git").mkdir(parents=True)
        self.invoke(error="nested repository")
        self.assertEqual(self.git("for-each-ref", REF), b"")
        self.assertFalse(self.gates.exists())

    def test_partial_delivery(self):
        head = self.baseline("obsolete", ".env")
        self.git("remote", "add", "origin", "https://example.invalid/repo")
        (self.repo / "task").write_text("update")
        (self.repo / "new file").write_text("new")
        (self.repo / "obsolete").unlink()
        (self.repo / "extra").write_text("untracked")
        self.invoke()
        self.command("phase", "qa")
        before = self.delivery_state()
        review = self.review("task", "new file", "obsolete")
        self.assertEqual(self.delivery_state(), before)
        self.assertEqual((review["project"], review["branch"], review["head"]),
                         ("sample", "refs/heads/existing", head.decode().strip()))
        self.approve(review, "obsolete", "new file", "task")
        self.assertFalse(self.gates.exists())
        (self.repo / "other").write_text("unrelated")
        self.finish("new file", "task", "obsolete")
        self.assertEqual(self.git("rev-parse", "HEAD^{tree}").decode().strip(), review["tree"])
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit", "oc-test"])
        self.assertEqual(self.git("rev-parse", "HEAD^"), head)
        self.assertEqual(self.git("branch", "--show-current"), b"existing\n")
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD").splitlines(),
                         [b"new file", b"obsolete", b"task"])
        self.assertEqual(self.git("show", "HEAD:task"), b"update")
        self.assertEqual(self.git("show", REF + ":other"), b"unrelated")
        self.assertEqual(self.git("status", "--porcelain"), b" M other\n?? extra\n")
        self.assertEqual((self.repo / "other").read_text(), "unrelated")
        operations = (self.home / "operations").read_text().splitlines()
        self.assertFalse({"fetch", "push", "pull", "ls-remote", "clone"} & set(operations))
        delivery = self.git("rev-parse", "HEAD").decode().strip()
        for reopen in (False, True):
            if reopen:
                self.invoke()
            record = self.progress("delivered", "publication", "delivered")
            self.assertEqual((record["head"], record["delivery"]), (delivery, delivery))
            self.assertIsNone(record["approval"])
            self.assertEqual(self.git("ls-tree", "HEAD", "--", ".factory"), b"")
            self.assertEqual(self.git("ls-tree", REF, "--", ".factory"), b"")
        for name in (".factory/state.json", ".factory/report.md"):
            self.finish(name, error="literal project-relative")
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit", "oc-test"])

    def test_delivery_requires_checkpoint_phase_and_approval(self):
        self.baseline()
        (self.repo / "task").write_text("candidate")
        self.command("review", "--", "task", error="matching factory checkpoint required")
        self.invoke()
        self.command("review", "--", "task", error="QA phase required")
        self.command("phase", "qa")
        before = self.delivery_state()
        self.review("task")
        self.finish("task", error="delivery approval required")
        self.assertEqual(self.delivery_state(), before)
        self.assertFalse(self.gates.exists())

    def test_stale_review_and_approval_leave_delivery_state_unchanged(self):
        self.baseline()
        task = self.repo / "task"
        task.write_text("candidate")
        self.invoke()
        self.command("phase", "qa")
        review = self.review("task")
        before = self.delivery_state()
        wrong_tree = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        self.approve(dict(review, tree=wrong_tree), "task", error="candidate tree does not match review")
        self.assertEqual(self.delivery_state(), before)
        task.write_text("changed after review")
        self.approve(review, "task", error="candidate tree does not match review")
        self.assertEqual(self.delivery_state(), before)
        self.git("branch", "alternate")
        self.git("symbolic-ref", "HEAD", "refs/heads/alternate")
        self.approve(review, "task", error="branch or HEAD does not match review")
        self.assertEqual(self.delivery_state(), before)

        self.git("symbolic-ref", "HEAD", review["branch"])
        task.write_text("candidate")
        self.approve(review, "task")
        before = self.delivery_state()
        task.write_text("changed after approval")
        self.finish("task", error="candidate tree does not match approval")
        self.assertEqual(self.delivery_state(), before)
        task.write_text("candidate")
        original_mode = task.stat().st_mode & 0o777
        task.chmod(original_mode ^ 0o100)
        self.finish("task", error="candidate tree does not match approval")
        self.assertEqual(self.delivery_state(), before)
        task.chmod(original_mode)
        # An unchanged selected file gives the same tree but a different literal path set.
        self.assertEqual(self.review("task", "other")["tree"], review["tree"])
        self.finish("task", "other", error="branch or paths do not match approval")
        self.assertEqual(self.delivery_state(), before)
        self.git("symbolic-ref", "HEAD", "refs/heads/alternate")
        self.finish("task", error="branch or paths do not match approval")
        self.assertEqual(self.delivery_state(), before)
        self.assertFalse(self.gates.exists())

    def test_phase_and_checkpoint_clear_unused_approval(self):
        self.baseline()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        for action in (("phase", "qa"), ("checkpoint",)):
            with self.subTest(action=action):
                review = self.authorize("task")
                self.assertEqual(self.progress("qa")["approval"]["tree"], review["tree"])
                self.command(*action)
                self.assertIsNone(self.progress("qa")["approval"])
                before = self.delivery_state()
                self.finish("task", error="delivery approval required")
                self.assertEqual(self.delivery_state(), before)
        self.assertFalse(self.gates.exists())

    def test_legacy_qa_state_has_no_delivery_approval(self):
        self.baseline()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        self.command("phase", "qa")
        legacy = self.progress("qa")
        del legacy["approval"]
        legacy["version"] = 1
        self.state.write_text(json.dumps(legacy))
        before = self.delivery_state()
        status = self.command("status").stdout
        self.assertIn("Phase: qa", status)
        self.assertNotIn("Approved tree:", status)
        self.finish("task", error="delivery approval required")
        self.assertEqual(self.delivery_state(), before)
        self.assertFalse(self.gates.exists())
        review = self.review("task")
        self.approve(review, "task")
        self.assertEqual(self.progress("qa")["approval"]["tree"], review["tree"])

    def test_failed_gates_and_changed_worktree(self):
        head = self.baseline()
        before = self.index.read_bytes()
        (self.repo / "task").write_text("candidate")
        self.invoke()
        for gate in ("oc-precommit", "oc-test"):
            self.gates.write_text("")
            self.authorize("task")
            self.finish("task", FAIL=gate, error=gate)
            self.assertIsNone(self.progress("qa", gate, "failed")["approval"])
            evidence = self.delivery_state()
            self.finish("task", error="delivery approval required")
            self.assertEqual(self.delivery_state(), evidence)
            self.invoke()
            self.progress("qa", gate, "failed")
            expected = ["oc-precommit"] if gate == "oc-precommit" else ["oc-precommit", "oc-test"]
            self.assertEqual(self.gates.read_text().splitlines(), expected)
            self.assertEqual(self.git("show", REF + ":task"), b"candidate")
            self.assertEqual(self.git("rev-parse", "HEAD"), head)
            self.assertEqual(self.index.read_bytes(), before)
        for gate in ("oc-bootstrap", "oc-precommit", "oc-test"):
            self.authorize("task")
            self.finish("task", MUTATE=gate, error="candidate changed")
            self.progress("qa", "oc-precommit" if gate == "oc-bootstrap" else gate, "failed")
            self.assertEqual(self.git("rev-parse", "HEAD"), head)
            self.assertEqual(self.index.read_bytes(), before)
        self.authorize("task")
        self.finish("task", LIVE_MUTATE="1", error="project changed")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), before)

    def test_precommit_scanner_error_blocks_publication(self):
        head = self.baseline()
        index = self.index.read_bytes()
        (self.repo / "task").write_text("candidate")
        precommit = HELPER.parents[1] / "scripts" / "oc-precommit"
        (self.scripts / "oc-precommit").write_bytes(precommit.read_bytes())
        grep = self.scripts / "grep"
        grep.write_text(
            "#!/usr/bin/env bash\n"
            'if [[ $4 == "^#!/" ]]; then exit 2; fi\n'
            'exec /usr/bin/grep "$@"\n'
        )
        grep.chmod(0o700)

        self.invoke()
        self.authorize("task")
        result = self.finish("task", error="oc-precommit")

        self.assertIn("Could not complete the shebang scan.", result.stderr)
        self.progress("qa", "oc-precommit", "failed")
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit"])
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), index)

    def test_isolated_candidate_needs_selected_file(self):
        head = self.baseline()
        index = self.index.read_bytes()
        (self.repo / "task").write_text("update")
        (self.repo / "live-only").write_text("dependency")
        self.invoke()
        self.authorize("task")
        self.finish("task", FAIL="oc-bootstrap", error="oc-bootstrap")
        self.progress("qa", "oc-precommit", "failed")
        self.assertFalse(self.gates.exists())
        self.authorize("task")
        self.finish("task", NEEDS="live-only", TMPDIR=str(self.repo), PYTHONPATH=str(self.repo),
                    UV_PROJECT_ENVIRONMENT=str(self.repo / ".venv"), error="oc-test")
        self.progress("qa", "oc-test", "failed")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), index)
        self.authorize("task", "live-only")
        self.finish("task", "live-only", NEEDS="live-only")
        self.assertEqual(self.git("show", "HEAD:live-only"), b"dependency")

    def test_native_boundary_applies_to_bootstrap_and_both_gates(self):
        self.baseline()
        sibling = self.home / "sibling"
        sibling.write_text("external")
        live = self.repo / "other"
        (self.repo / "task").write_text("update")
        self.invoke()
        self.authorize("task")
        self.finish("task", BOUNDARY=os.pathsep.join(map(str, (live, sibling))))
        self.assertEqual(live.read_text(), "original")
        self.assertEqual(sibling.read_text(), "external")
        self.assertEqual(self.gates.read_text().splitlines(), ["oc-precommit", "oc-test"])

    def test_bootstrap_cannot_read_declared_external_requirement(self):
        head = self.baseline()
        index = self.index.read_bytes()
        archive = self.home / "example.whl"
        archive.write_text("external archive")
        (self.repo / "requirements.txt").write_text(f"example @ {archive.as_uri()}\n")
        self.invoke()
        self.authorize("requirements.txt")
        self.finish("requirements.txt", EXTERNAL_REQUIREMENT="1", error="PermissionError")
        self.progress("qa", "oc-precommit", "failed")
        self.assertFalse(self.gates.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), index)

    def test_landlock_setup_failure_does_not_execute_bootstrap(self):
        head = self.baseline()
        index = self.index.read_bytes()
        (self.repo / "task").write_text("update")
        self.invoke()
        self.authorize("task")
        result = self.finish("task", FAIL_LANDLOCK="1", error="Landlock set no-new-privileges")
        self.assertNotIn("private gate output", result.stderr)
        self.progress("qa", "oc-precommit", "failed")
        self.assertFalse(self.gates.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), index)

    def test_candidate_uses_raw_modes_and_preserves_unselected_head(self):
        self.baseline(".gitattributes", "obsolete")
        (self.repo / ".gitattributes").write_text("task text eol=lf\n")
        protected = self.repo / ".opencode/settings"
        protected.parent.mkdir()
        protected.write_text("tracked configuration")
        self.git("add", "--", ".gitattributes", ".opencode/settings")
        self.git("commit", "-qm", "configure")
        protected.write_text("live configuration")
        (self.repo / "other").write_text("live edit")
        (self.repo / "obsolete").unlink()
        task = self.repo / "task"
        task.write_bytes(b"raw\r\n")
        task.chmod(0o755)
        self.invoke()
        self.authorize("task", "obsolete")
        self.finish("task", "obsolete", PROBE="1")
        self.assertEqual(self.git("show", "HEAD:task"), b"raw\r\n")
        self.assertTrue(self.git("ls-tree", "HEAD", "task").startswith(b"100755 "))

    def test_candidate_rejects_link_escaping_only_after_overlay(self):
        self.baseline()
        (self.repo / "nested").mkdir()
        (self.repo / "nested/target").write_text("inside")
        link = self.repo / "nested/link"
        link.symlink_to("../../external")
        self.git("add", "--", "nested")
        self.git("commit", "-qm", "add linked path")
        head = self.git("rev-parse", "HEAD")
        index = self.index.read_bytes()
        link.unlink()
        link.symlink_to("target")
        (self.repo / "task").write_text("update")
        self.invoke()
        self.authorize("task")
        self.finish("task", error="escaping candidate symlink")
        self.progress("qa", "oc-precommit", "failed")
        self.assertFalse(self.gates.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), index)
        self.authorize("task", "nested/link")
        self.finish("task", "nested/link")
        self.assertEqual(self.git("show", "HEAD:nested/link"), b"target")

    def test_ref_races_preserve_competing_update(self):
        head = self.baseline()
        before = self.index.read_bytes()
        self.invoke()
        checkpoint = self.git("rev-parse", REF)
        (self.repo / "task").write_text("candidate")
        self.invoke(RACE=REF, WINNER=head.decode().strip(), error="update-ref failed")
        self.assertEqual(self.git("rev-parse", REF), head)
        self.invoke()
        self.authorize("task")
        self.finish("task", RACE="refs/heads/existing", WINNER=checkpoint.decode().strip(),
                    error="update-ref failed")
        self.assertEqual(self.git("rev-parse", "HEAD"), checkpoint)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertFalse((self.repo / ".git/index.lock").exists())
