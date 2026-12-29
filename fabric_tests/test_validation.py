import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
TOOLS = ("ruff", "isort", "mypy", "pytest")
STUB = """#!/usr/bin/env bash
echo "$0 $*" >> calls
if [[ ${LOG_ARGV:-} ]]; then
    printf '%s\\0' "$0" "$@" >> argv
    printf '\\0' >> argv
fi
if [[ ${MISSING:-} && $1 == -I ]]; then
    echo "No module named $3" >&2
    exit 1
fi
if [[ ${STUB_FAIL:-} && "$0 $*" == *"$STUB_FAIL"* ]]; then
    echo "tool diagnostic" >&2
    exit 23
fi
if [[ ${OC_VALIDATION_SCRATCH:-} && ${0##*/} == uv ]]; then
    case "$1" in
        sync)
            venv=$UV_PROJECT_ENVIRONMENT
            [[ " $* " == *" --locked "* ]] || echo "generated lock" > uv.lock
            ;;
        venv) venv=${@: -1} ;;
        *) exit 0 ;;
    esac
    mkdir -p "$venv/bin"
    touch "$venv/pyvenv.cfg"
    cp "$0" "$venv/bin/python3"
fi
"""


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="validation "))
        trash = self.root.parent / f".factory-trash-{os.getuid()}"
        trash.mkdir(mode=0o700, exist_ok=True)
        self.addCleanup(self.root.rename, trash / self.root.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("bash", "cp", "dirname", "grep", "mkdir", "realpath", "stat", "touch", "unlink"):
            (self.bin / name).symlink_to(Path("/usr/bin") / name)
        self.stub(self.bin / "python3")
        self.stub(self.bin / "uv")

    def stub(self, path):
        path.write_text(STUB)
        path.chmod(0o700)

    def local_env(self):
        venv = self.root / ".venv"
        (venv / "bin").mkdir(parents=True)
        (venv / "pyvenv.cfg").touch()
        self.stub(venv / "bin/python3")

    def invoke(self, script, expected, *args, **env):
        log = self.root / "calls"
        log.write_text("")
        result = subprocess.run(
            [SCRIPTS / f"oc-{script}", *args],
            cwd=self.root,
            check=False,
            env={"PATH": f"{self.bin}:{SCRIPTS}", "HOME": str(self.root), **env},
            stdin=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            stdout=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.returncode, expected, result.stdout)
        self.calls = log.read_text().splitlines()
        return result.stdout

    def test_bootstrap_stops_at_failed_uv_command(self):
        for manifest, failure in (
            ("pyproject.toml", "uv add --dev"),
            ("pyproject.toml", "uv sync"),
            ("requirements.txt", "-r requirements.txt"),
            ("requirements-dev.txt", "-r requirements-dev.txt"),
            (None, "pytest pytest-cov"),
        ):
            with self.subTest(failure=failure):
                if manifest:
                    (self.root / manifest).touch()
                output = self.invoke("bootstrap", 23, STUB_FAIL=failure)
                self.assertIn(failure, self.calls[-1])
                self.assertIn("tool diagnostic", output)
                self.assertNotIn("Bootstrap complete", output)
                if manifest:
                    (self.root / manifest).unlink()

    def test_bootstrap_requires_coverage_plugin(self):
        self.local_env()
        output = self.invoke("bootstrap", 23, STUB_FAIL="import pytest_cov.plugin")
        self.assertNotIn("Bootstrap complete", output)
        self.assertIn("--python .venv/bin/python3", self.calls[0])

    def test_validation_bootstrap_uses_candidate_inputs(self):
        project = self.root / "pyproject.toml"
        lock = self.root / "uv.lock"
        project.write_text("candidate manifest")
        for locked in (True, False):
            with self.subTest(locked=locked):
                if locked:
                    lock.write_text("candidate lock")
                scratch = self.root / f"uv-{locked}"
                self.invoke("bootstrap", 0, "--validation", OC_VALIDATION_SCRATCH=str(scratch))
                self.assertIn("uv sync", self.calls[0])
                self.assertEqual("--locked" in self.calls[0], locked)
                self.assertEqual(project.read_text(), "candidate manifest")
                if locked:
                    self.assertEqual(lock.read_text(), "candidate lock")
                    lock.unlink()
                else:
                    self.assertFalse(lock.exists())
                self.assertIn(f"{scratch}/venv/bin/python3", self.calls[-1])
        project.unlink()
        for manifest in ("requirements.txt", "requirements-dev.txt", None):
            with self.subTest(manifest=manifest):
                if manifest:
                    (self.root / manifest).touch()
                scratch = self.root / f"install-{manifest}"
                self.invoke("bootstrap", 0, "--validation", OC_VALIDATION_SCRATCH=str(scratch))
                self.assertIn(f'uv venv --python /usr/local/bin/python3 {scratch}/venv', self.calls[0])
                self.assertIn("pytest pytest-cov ruff isort mypy", self.calls[1])
                if manifest:
                    self.assertIn(f"-r {manifest}", self.calls[1])
                    (self.root / manifest).unlink()
                else:
                    self.assertNotIn("-r ", self.calls[1])

    def test_validation_does_not_replace_missing_project_dev_tools(self):
        (self.root / "pyproject.toml").touch()
        output = self.invoke("bootstrap", 1, "--validation",
                             OC_VALIDATION_SCRATCH=str(self.root / "scratch"), MISSING="1")
        self.assertIn("Factory validation requires working pytest", output)
        self.assertFalse(any("uv add " in call or "uv pip " in call for call in self.calls))

    def test_validation_gates_require_scratch_python(self):
        self.local_env()
        scratch = self.root / "scratch"
        output = self.invoke("test", 1, OC_VALIDATION_SCRATCH=str(scratch))
        self.assertIn("Missing factory validation interpreter", output)
        self.assertEqual(self.calls, [])
        scratch.mkdir()
        (self.root / ".venv").rename(scratch / "venv")
        self.invoke("test", 0, OC_VALIDATION_SCRATCH=str(scratch))
        self.assertIn(f"{scratch}/venv/bin/python3 -I -B -m pytest", self.calls[0])
        self.assertIn(f"--cov-report=html:{scratch}/coverage-html", self.calls[0])
        self.assertIn(f"-o cache_dir={scratch}/pytest-cache", self.calls[0])

    def test_missing_modules_fail_lint_and_precommit(self):
        for script in ("lint", "precommit"):
            with self.subTest(script=script):
                output = self.invoke(script, 1, MISSING="1")
                for tool in TOOLS[:3]:
                    self.assertIn(f"No module named {tool}", output)
                    self.assertNotIn(f"[OK] {tool}", output)

    def test_precommit_reports_secret_locations_without_source(self):
        credential = "synthetic-credential-for-regression"
        (self.root / "example:settings.py").write_text(
            f'# Example\nprint("api_key = \'{credential}\'")\n'
        )
        (self.root / "test_settings.py").write_text(f'api_key = "{credential}"\n')
        (self.root / "placeholder.py").write_text(f'api_key = "{credential}"  # TODO\n')

        output = self.invoke("precommit", 1)

        self.assertIn("Possible hardcoded secrets found:", output)
        self.assertIn("./example:settings.py:2", output)
        self.assertNotIn(credential, output)
        self.assertNotIn("test_settings.py", output)
        self.assertNotIn("placeholder.py", output)
        self.assertEqual(self.calls, [])

    def test_precommit_accepts_clean_scans_and_runs_lint(self):
        (self.root / "example.py").write_text("#!/usr/bin/env python3\n")
        (self.root / "test_example.py").write_text('print("test-only")\n')

        output = self.invoke("precommit", 0)

        self.assertIn("[OK] No debug prints found", output)
        self.assertIn("[OK] Shebangs OK", output)
        self.assertEqual(len(self.calls), 3)

    def test_precommit_reports_debug_and_shebang_locations_without_source(self):
        (self.root / "example:settings.py").write_text(
            '#!/unexpected-interpreter\nprint("private-output_test.py")\n'
        )

        output = self.invoke("precommit", 1)

        self.assertIn("Found print() calls in non-test files:\n./example:settings.py:2", output)
        self.assertIn("Non-standard shebangs found:\n./example:settings.py:1", output)
        self.assertNotIn("private-output", output)
        self.assertNotIn("unexpected-interpreter", output)
        self.assertEqual(self.calls, [])

    def test_precommit_fails_when_either_scan_cannot_complete(self):
        grep = self.bin / "grep"
        grep.unlink()
        grep.write_text(
            "#!/usr/bin/env bash\n"
            'if [[ $4 == "$BROKEN_PATTERN" ]]; then\n'
            "    echo 'private grep diagnostic' >&2\n"
            "    exit 2\n"
            "fi\n"
            'exec /usr/bin/grep "$@"\n'
        )
        grep.chmod(0o700)

        for pattern, check, clean_message in (
            (r"^\s*print(", "debug print", "No debug prints found"),
            ("^#!/", "shebang", "Shebangs OK"),
        ):
            with self.subTest(check=check):
                output = self.invoke("precommit", 1, BROKEN_PATTERN=pattern)
                self.assertIn(f"Could not complete the {check} scan.", output)
                self.assertNotIn(clean_message, output)
                self.assertNotIn("private grep diagnostic", output)
                self.assertEqual(self.calls, [])

    def test_module_failure_is_reported_once_and_lint_continues(self):
        output = self.invoke("lint", 1, STUB_FAIL="-m ruff check")
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(self.calls[0].endswith("python3 -I -m ruff check ."))
        self.assertEqual(output.count("tool diagnostic"), 1)
        self.assertNotIn("[OK] ruff", output)
        self.assertIn("[OK] mypy", output)

    def test_local_environment_takes_priority(self):
        for tool in TOOLS:
            self.stub(self.bin / tool)
        self.local_env()
        (self.root / "assigned.py").touch()
        for script, count, args in (
            ("lint", 3, ()),
            ("fix", 2, ("assigned.py",)),
            ("test", 1, ()),
        ):
            with self.subTest(script=script):
                self.invoke(script, 0, *args)
                self.assertEqual(len(self.calls), count)
                for call in self.calls:
                    self.assertIn(".venv/bin/python3 -I -m ", call)
        (self.root / ".venv/pyvenv.cfg").unlink()
        self.invoke("lint", 1)
        self.assertEqual(self.calls, [])

    def test_fix_passes_only_literal_assigned_files(self):
        names = ("two words.py", "-leading.py", "nested/absolute.py", "nested/relative.py")
        (self.root / "nested").mkdir()
        for name in (*names, "unassigned.py"):
            (self.root / name).touch()
        self.invoke("fix", 0, "--", names[0], names[1], str(self.root / names[2]), names[3], LOG_ARGV="1")

        calls = (self.root / "argv").read_text().split("\0\0")
        python = [str(self.bin / "python3"), "-I", "-m"]
        files = ["--", *(f"./{name}" for name in names)]
        self.assertEqual(
            [call.split("\0") for call in calls],
            [
                [*python, "ruff", "check", "--fix", "--force-exclude", *files],
                [*python, "isort", "--settings-path", ".", "--filter-files", *files],
                [""],
            ],
        )

    def test_fix_requires_file_arguments(self):
        for args in ((), ("--",)):
            with self.subTest(args=args):
                output = self.invoke("fix", 2, *args)
                self.assertIn("Usage: oc-fix [--] FILE ...", output)
                self.assertEqual(self.calls, [])

    def test_fix_rejects_invalid_paths_before_running_either_formatter(self):
        (self.root / "assigned.py").touch()
        (self.root / "nested").mkdir()
        (self.root / "directory-link").symlink_to("nested", target_is_directory=True)
        (self.root / "file-link.py").symlink_to("assigned.py")
        (self.root / "linked.py").touch()
        (self.root / "hardlink.py").hardlink_to(self.root / "linked.py")
        outside = Path("/usr/bin/bash")
        for path in (
            "",
            "missing.py",
            "nested",
            "file-link.py",
            "directory-link/../assigned.py",
            "hardlink.py",
            "linked.py",
            str(outside),
            os.path.relpath(outside, self.root),
        ):
            with self.subTest(path=path):
                output = self.invoke("fix", 2, "assigned.py", path)
                self.assertIn("expected an existing project-local regular file", output)
                self.assertEqual(self.calls, [])

    def test_fix_stops_on_failure(self):
        (self.root / "assigned.py").touch()
        for failure, count in (("ruff check --fix", 1), ("isort --settings-path", 2)):
            with self.subTest(failure=failure):
                output = self.invoke("fix", 23, "assigned.py", STUB_FAIL=failure)
                self.assertEqual(len(self.calls), count)
                self.assertIn("tool diagnostic", output)
                self.assertNotIn("Auto-fix complete", output)

    def test_pytest_coverage_arguments_and_exit_status(self):
        (self.root / "tests").mkdir()
        self.invoke("test", 23, "-q", STUB_FAIL="-m pytest")
        self.assertEqual(len(self.calls), 1)
        self.assertIn("--cov=.", self.calls[0])
        self.assertIn("--cov-fail-under=70 tests/ -q", self.calls[0])
        self.stub(self.bin / "pytest")
        self.invoke("test", 23, STUB_FAIL="/bin/pytest", OC_COV_THRESHOLD="91")
        self.assertEqual(len(self.calls), 1)
        self.assertIn("--cov-fail-under=91", self.calls[0])
