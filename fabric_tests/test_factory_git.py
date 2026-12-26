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
module["GATE_DIR"] = Path.cwd().parent
git = module["git"]
def observed(*args, **kwargs):
    with open("../operations", "a") as log:
        print(args[0], file=log)
    if args[:2] == ("update-ref", "--no-deref") and args[2] == os.getenv("RACE"):
        git("update-ref", args[2], os.environ["WINNER"])
    result = git(*args, **kwargs)
    if args == ("rev-parse", "--show-toplevel"):
        assert result == os.fsencode(Path.cwd()) + b"\\n"
        return b"/workspace\\n"
    return result
module["git"] = observed
try:
    main()
except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
    sys.exit(str(error))
"""

GATE = """#!/usr/bin/env python3
import os, sys
from pathlib import Path
gate = Path(sys.argv[0]).name
with open("../gates", "a") as log:
    print(gate, file=log)
if gate == os.getenv("FAIL"):
    sys.exit(1)
if gate == "oc-test" and os.getenv("MUTATE"):
    Path("task").write_text("changed by validation")
"""


class FactoryGitTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="factory git ")).resolve()
        trash = self.home.parent / f".factory-trash-{os.getuid()}"
        trash.mkdir(mode=0o700, exist_ok=True)
        self.addCleanup(self.home.rename, trash / self.home.name)
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.index = self.repo / ".git/index"
        self.gates = self.home / "gates"
        self.env = {
            "PATH": f"{self.home}:{os.defpath}", "HOME": str(self.home),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "",
            "FACTORY_PROJECT": "sample",
        }
        for name in ("oc-precommit", "oc-test"):
            gate = self.home / name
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

    def invoke(self, *paths, error=None, **env):
        args = ["finish", "-m", "test: deliver", "--", *paths] if paths else ["checkpoint"]
        result = subprocess.run(
            [sys.executable, "-I", "-c", DRIVER, str(HELPER), *args],
            cwd=self.repo, env={**self.env, **env}, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=10, check=False,
        )
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
        else:
            self.assertIn(f"{REF} {self.git('rev-parse', REF).decode().strip()}", result.stderr)

    def test_unborn_branch_recovery(self):
        task = self.repo / "task"
        original = b"\x00initial\r\n\xff"
        task.write_bytes(original)
        self.invoke()
        first = self.git("rev-parse", REF)
        task.write_bytes(b"bad edit")
        self.invoke()
        self.assertEqual(self.git("rev-parse", REF + "^"), first)
        self.assertEqual(self.git("show", REF + ":task"), b"bad edit")
        self.assertEqual(self.git("branch", "--list"), b"")
        self.assertFalse(self.index.exists())
        self.git("restore", "--source", REF + "^", "--worktree", "--", "task")
        self.assertEqual(task.read_bytes(), original)
        self.invoke("task")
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
        self.invoke("task", error="staged changes")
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
        for name in ("config.txt", "notes"):
            self.invoke(name, error="possible credential")
        self.invoke("ignored", error="ignored delivery path")
        self.assertFalse(self.gates.exists())

    def test_unsafe_paths(self):
        self.baseline()
        for name in (".", "../task", "/task", "*.py", ":(glob)task", ".git/config", ".env"):
            with self.subTest(name=name):
                self.invoke(name, error="literal project-relative")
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
        (self.repo / "other").write_text("unrelated")
        (self.repo / "extra").write_text("untracked")
        self.invoke("task", "new file", "obsolete")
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

    def test_failed_gates_and_changed_worktree(self):
        head = self.baseline()
        before = self.index.read_bytes()
        (self.repo / "task").write_text("candidate")
        for gate in ("oc-precommit", "oc-test"):
            self.gates.write_text("")
            self.invoke("task", FAIL=gate, error=gate)
            expected = ["oc-precommit"] if gate == "oc-precommit" else ["oc-precommit", "oc-test"]
            self.assertEqual(self.gates.read_text().splitlines(), expected)
            self.assertEqual(self.git("show", REF + ":task"), b"candidate")
            self.assertEqual(self.git("rev-parse", "HEAD"), head)
            self.assertEqual(self.index.read_bytes(), before)
        self.invoke("task", MUTATE="1", error="project changed")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.index.read_bytes(), before)

    def test_ref_races_preserve_competing_update(self):
        head = self.baseline()
        before = self.index.read_bytes()
        self.invoke()
        checkpoint = self.git("rev-parse", REF)
        (self.repo / "task").write_text("candidate")
        self.invoke(RACE=REF, WINNER=head.decode().strip(), error="update-ref failed")
        self.assertEqual(self.git("rev-parse", REF), head)
        self.invoke("task", RACE="refs/heads/existing", WINNER=checkpoint.decode().strip(),
                    error="update-ref failed")
        self.assertEqual(self.git("rev-parse", "HEAD"), checkpoint)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertFalse((self.repo / ".git/index.lock").exists())
