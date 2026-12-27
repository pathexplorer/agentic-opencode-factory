import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

COMMAND = Path(__file__).resolve().parents[1] / "bin/oc-sync"
WRITER = "technical-writer"
REVIEW_ONLY = ("bash-context-guard", "config-manifest", "invariant-audit")
UPDATE = b"new writer\r\nno final newline"


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="factory sync QA ")).resolve()
        trash = self.root.parent / f".factory-trash-{os.getuid()}"
        trash.mkdir(mode=0o700, exist_ok=True)
        self.addCleanup(self.root.rename, trash / self.root.name)
        self.home = self.root / "home"
        repo = self.root / "repo"
        self.command = repo / "bin/oc-sync"
        self.command.parent.mkdir(parents=True)
        shutil.copyfile(COMMAND, self.command)
        self.base = repo / "skills-baseline.json"
        self.host = self.home / ".config/opencode/skills"
        self.factory = repo / "container/skills"
        self.source = self.host / WRITER / "SKILL.md"
        self.target = self.factory / WRITER / "SKILL.md"
        self.entries = {}
        for name in (*REVIEW_ONLY, WRITER):
            pair = {}
            for side, root in (("source", self.host), ("factory", self.factory)):
                path = root / name / "SKILL.md"
                path.parent.mkdir(parents=True)
                data = b"writer\n" if name == WRITER else f"{name} {side}\n".encode()
                path.write_bytes(data)
                pair[side] = hashlib.sha256(data).hexdigest()
                (path.parent / "notes").write_bytes(data)
            self.entries[name] = pair
        self.base.write_text(json.dumps(self.entries), encoding="utf-8")
        for root in (self.host, self.factory):
            (root / "other").mkdir()
            (root / "other/SKILL.md").write_bytes(root.name.encode() + b" unrelated")

    def snapshot(self):
        result = {}
        for path in self.root.rglob("*"):
            info = path.lstat()
            if path.is_symlink():
                result[path] = path.readlink()
            elif path.is_file():
                result[path] = (info.st_ino, info.st_mtime_ns, path.read_bytes())
            else:
                result[path] = info.st_mode
        return result

    def invoke(self, *args, status=0, prefix=(), changed=()):
        before = self.snapshot()
        proc = subprocess.run(
            [sys.executable, "-I", *prefix, self.command, *args],
            cwd=self.root,
            env={"HOME": str(self.home)},
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(proc.returncode, status, proc.stdout + proc.stderr)
        after = self.snapshot()
        for path in changed:
            self.assertNotEqual(before.pop(path), after.pop(path))
        self.assertEqual(before, after)
        return proc

    def test_exactly_one_mode(self):
        for args in ((), ("--check", "--apply"), ("--apply", "--apply")):
            with self.subTest(args=args):
                self.invoke(*args, status=2)

    def test_clean_and_idempotent(self):
        for mode in ("--check", "--diff", "--apply"):
            output = self.invoke(mode).stdout
            self.assertNotIn("--- ", output)
            for name in self.entries:
                self.assertIn(f"{name}: upstream=clean local=clean", output)

    def test_upstream_review_and_apply(self):
        self.source.write_bytes(UPDATE)
        report = self.invoke("--check", status=1).stdout
        self.assertIn(f"{WRITER}: upstream=changed local=clean", report)
        self.assertNotIn("new writer", report)
        diff = self.invoke("--diff", status=1).stdout
        self.assertIn(
            f"--- factory/{WRITER}/SKILL.md\n+++ host/{WRITER}/SKILL.md", diff
        )
        self.assertIn("-writer\n+new writer", diff)
        self.assertNotIn("config-manifest factory", diff)
        self.invoke("--apply", changed=(self.target, self.base))
        self.assertEqual(self.target.read_bytes(), UPDATE)
        self.entries[WRITER] = dict.fromkeys(
            ("source", "factory"), hashlib.sha256(UPDATE).hexdigest()
        )
        self.assertEqual(json.loads(self.base.read_bytes()), self.entries)
        self.invoke("--check")
        self.invoke("--apply")

    def test_local_and_dual_drift(self):
        self.target.write_bytes(b"local edit\n")
        for upstream in ("clean", "changed"):
            with self.subTest(upstream=upstream):
                for mode in ("--check", "--diff", "--apply"):
                    report = self.invoke(mode, status=1).stdout
                    self.assertIn(
                        f"{WRITER}: upstream={upstream} local=changed", report
                    )
            self.source.write_bytes(UPDATE)

    def test_review_only_edits_stay_pending_across_writer_update(self):
        (self.host / "bash-context-guard" / "SKILL.md").write_bytes(b"upstream\n")
        (self.factory / "config-manifest" / "SKILL.md").write_bytes(b"local\n")
        (self.host / "invariant-audit" / "SKILL.md").write_bytes(b"unreviewed audit instructions\n")
        self.source.write_bytes(UPDATE)
        self.invoke("--apply", status=1, changed=(self.target, self.base))
        self.assertEqual(self.target.read_bytes(), UPDATE)
        entries = json.loads(self.base.read_bytes())
        for name in REVIEW_ONLY:
            self.assertEqual(entries[name], self.entries[name])
        report = self.invoke("--apply", status=1).stdout
        self.assertIn("bash-context-guard: upstream=changed local=clean", report)
        self.assertIn("config-manifest: upstream=clean local=changed", report)
        self.assertIn("invariant-audit: upstream=changed local=clean", report)

    def test_invalid_baselines_block_apply(self):
        self.source.write_bytes(UPDATE)
        valid = self.base.read_bytes()
        pair = self.entries[WRITER]
        for data in (
            b"{",
            b"{}",
            b'{"technical-writer": {},' + valid[1:],
            json.dumps({**self.entries, "../other": pair}).encode(),
            valid.replace(pair["source"].encode(), b"invalid"),
            valid.replace(pair["source"].encode(), b"a" * 64, 1),
        ):
            with self.subTest(data=data):
                self.base.write_bytes(data)
                self.invoke("--apply", status=2)

    def test_unsafe_inputs_block_apply(self):
        self.source.write_bytes(UPDATE)
        for path in (self.source, self.target, self.base, self.target.parent):
            with self.subTest(path=path):
                saved = path.rename(self.root / "saved")
                self.invoke("--apply", status=2)
                path.symlink_to(saved)
                self.invoke("--apply", status=2)
                path.unlink()
                saved.rename(path)
        adapted = self.host / "invariant-audit" / "SKILL.md"
        for data in (b" ", b"\xff", b"text\0"):
            adapted.write_bytes(data)
            self.invoke("--apply", status=2)
        adapted.unlink()
        os.mkfifo(adapted)
        self.invoke("--apply", status=2)

    def test_failed_renames_leave_baseline_unmodified_and_no_temp_files(self):
        self.source.write_bytes(UPDATE)
        for path in (self.target, self.base):
            with self.subTest(path=path):
                script = """
import os, runpy, sys
from pathlib import Path
_, blocked, *sys.argv = sys.argv
rename = os.replace
def fail(src, dst):
    if Path(dst) == Path(blocked):
        raise OSError("injected failure")
    rename(src, dst)
os.replace = fail
runpy.run_path(sys.argv[0], run_name="__main__")
"""
                changed = (self.target,) if path == self.base else ()
                proc = self.invoke(
                    "--apply", status=2, prefix=("-c", script, path), changed=changed
                )
                self.assertIn("injected failure", proc.stderr)
        self.assertEqual(self.target.read_bytes(), UPDATE)
        self.invoke("--apply", status=1)
