#!/usr/bin/env python3
"""Local checkpoints and validated delivery for the mounted factory project."""

import argparse
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path("/workspace")
META = ROOT / ".git"
GATE_DIR = Path("/opt/oc-scripts")
MAX_FILE_BYTES = 32 * 1024 * 1024
PHASES = ("intake", "design", "implementation", "qa")
GATES = ("oc-precommit", "oc-test")
MAX_STATE = 4096
PROTECTED = re.compile(
    r"^(?:\.git|\.factory|\.ssh|\.aws|\.docker|\.gnupg|\.netrc|\.pgpass|\.npmrc|\.pypirc|"
    r"\.git-credentials|\.envrc|\.?venv|env|virtualenv|node_modules|__pycache__|"
    r"\.cache|\.pytest_cache|\.ruff_cache|\.mypy_cache|\.tox|\.nox|\.coverage|"
    r"\.coverage_html|htmlcov|coverage|build|dist|target|out|\.next|\.opencode|\.uv-cache)$|"
    r"^(?:.*\.env|\.?secrets?|credentials?|auth\.json|keys\.json|service[-_]account\.json|"
    r"id_(?:rsa|dsa|ecdsa|ed25519))(?:\.|$)|"
    r"\.(?:pem|key|p12|pfx|jks|keystore|ppk|py[co]|egg-info|log)$|"
    r"(?:api[_-]?key|secret[_-]?key|access[_-]?token)", re.IGNORECASE
)
SIGNATURE = re.compile(
    rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    rb"\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{20,}|\b(?:xox[baprs]-|[sr]k_live_)[\w-]{10,}|"
    rb"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}"
)
ASSIGNMENT = re.compile(
    rb"""\b(?:\w+_)?(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|"""
    rb"""client[_-]?secret|private[_-]?key|secret|password|token)\b["']?\s*[:=]\s*"""
    rb"""(?:["']([^"'\r\n]{4,})["']|([\w/+.-]{12,})(?![\w/+.(~-]))""", re.IGNORECASE
)
PLACEHOLDER = re.compile(rb"^(?:your[-_]|replace[-_]?me|placeholder|example|dummy|x+$|\$\{)", re.IGNORECASE)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def git(*args, index=None, data=b"", allowed=(0,)):
    env = {
        "PATH": "/usr/bin:/bin", "HOME": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "", "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_CEILING_DIRECTORIES": "/", "GIT_TERMINAL_PROMPT": "0",
    }
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
         "-c", "user.name=Factory", "-c", "user.email=factory@localhost", *args],
        env=env, input=data, capture_output=True, check=False,
    )
    require(result.returncode in allowed, f"git {args[0]} failed")
    return result.stdout


def walk_error(error):
    raise error


def inspect_project():
    require(Path.cwd() == ROOT, "run only from /workspace")
    require(not META.is_symlink() and (not META.exists() or META.is_dir()),
            "external Git metadata")
    for base, dirs, files in os.walk(ROOT, onerror=walk_error):
        path = Path(base)
        if path == ROOT:
            if ".git" in dirs:
                dirs.remove(".git")
        else:
            require(".git" not in dirs + files, "nested repository")
        require(not ("HEAD" in files and {"objects", "refs"} <= set(dirs)), "bare repository")
    if not META.exists():
        git("init", "-q", "-b", "main", "--template=")
    for base, dirs, files in os.walk(META, onerror=walk_error):
        require(not any((Path(base) / p).is_symlink() for p in dirs + files),
                "linked Git metadata")
    for name in ("commondir", "objects/info/alternates", "objects/info/http-alternates",
                 "index.lock", "config.worktree"):
        require(not (META / name).exists(), "external or busy Git metadata")
    keys = git("config", "--local", "--no-includes", "--name-only", "--list").lower()
    require(not re.search(rb"^(?:include|core\.worktree|filter\.|extensions\.worktreeconfig)", keys, re.MULTILINE),
            "unsupported local Git configuration")
    require(git("rev-parse", "--show-toplevel") == b"/workspace\n", "unexpected worktree")


def revision(ref):
    return git("rev-parse", "--verify", "--quiet", ref, allowed=(0, 1)).strip().decode()


def state():
    branch = git("symbolic-ref", "-q", "HEAD", allowed=(0, 1)).strip().decode()
    head = revision("HEAD")
    require(head or branch.startswith("refs/heads/"), "invalid HEAD")
    return branch, head


def validate(record, project):
    fields = {"version", "project", "phase", "gate", "outcome", "timestamp",
              "head", "checkpoint", "delivery"}
    error = "invalid factory state"
    require(isinstance(record, dict) and record.keys() == fields, error)
    require(type(record["version"]) is int and record["version"] == 1
            and record["project"] == project and type(record["timestamp"]) is int
            and 0 < record["timestamp"] < 10**11, error)
    phase, gate, outcome = record["phase"], record["gate"], record["outcome"]
    require(phase in (*PHASES, "delivered"), error)
    if phase == "delivered":
        require(gate == "publication" and outcome == "delivered", error)
    elif gate == "none":
        require(outcome == "in_progress", error)
    elif gate == "publication":
        require(phase == "qa" and outcome == "pending", error)
    else:
        require(phase == "qa" and gate in GATES and outcome in ("running", "passed", "failed"), error)
    checkpoint = record["checkpoint"]
    require(isinstance(checkpoint, str) and len(checkpoint) in (40, 64), error)
    for oid in (checkpoint, record["head"], record["delivery"]):
        if oid is None:
            continue
        require(isinstance(oid, str) and len(oid) == len(checkpoint)
                and re.fullmatch("[0-9a-f]+", oid) and int(oid, 16), error)
    require((record["delivery"] is not None) == (gate == "publication"), error)
    if phase == "delivered":
        require(record["head"] == record["delivery"], error)


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate factory state field")
    return result


def metadata(root):
    directory = root / ".factory"
    if not directory.exists() and not directory.is_symlink():
        return None
    require(stat.S_ISDIR(directory.lstat().st_mode), "unsafe .factory directory")
    for name in ("state.json", "report.md"):
        path = directory / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX_STATE,
                "unsafe or oversized factory metadata")
    if not (directory / "state.json").exists():
        require(not (directory / "report.md").exists(), "missing factory state")
        return None
    return directory


def load_progress(root, project):
    directory = metadata(root)
    if directory is None:
        return None
    fd = os.open(directory / "state.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        raw = source.read(MAX_STATE + 1)
    require(len(raw) <= MAX_STATE, "oversized factory state")
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError("invalid factory state") from None
    validate(record, project)
    return record


def report(record):
    return (
        f"# Factory progress: {record['project']}\n\n"
        f"- Phase: {record['phase']}\n- Gate: {record['gate']}\n"
        f"- Outcome: {record['outcome']}\n- Updated (Unix seconds): {record['timestamp']}\n"
        f"- HEAD: {record['head'] or 'unborn'}\n- Checkpoint: {record['checkpoint']}\n"
        f"- Delivery: {record['delivery'] or 'none'}\n"
    )


def atomic_write(path, text):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.write(text)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def check_reserved(head):
    require(not git("ls-files", "-z", "--", ".factory")
            and not (head and git("ls-tree", "-z", head, "--", ".factory")),
            "tracked .factory collision")


def save_progress(record, **changes):
    record.update(changes, timestamp=int(time.time()))
    validate(record, os.environ["FACTORY_PROJECT"])
    check_reserved(revision("HEAD"))
    directory = ROOT / ".factory"
    directory.mkdir(mode=0o700, exist_ok=True)
    metadata(ROOT)
    atomic_write(directory / "state.json", json.dumps(record, sort_keys=True) + "\n")
    atomic_write(directory / "report.md", report(record))


def exclude_progress():
    info = META / "info"
    info.mkdir(exist_ok=True)
    path = info / "exclude"
    if path.exists():
        attrs = path.lstat()
        require(stat.S_ISREG(attrs.st_mode) and attrs.st_nlink == 1, "unsafe Git exclude file")
    with path.open("a+b") as target:
        target.seek(0)
        if not any(line.rstrip() == b"/.factory/" for line in target):
            target.write(b"\n/.factory/\n")


def names(raw):
    return {os.fsdecode(p) for p in raw.split(b"\0") if p}


def protected(path):
    return "/.local/share/opencode/" in f"/{path}/" or any(
        PROTECTED.search(p) and p != ".env.example" for p in path.parts
    )


def entry(path):
    require(path.resolve().is_relative_to(ROOT) and not path.resolve().is_relative_to(META),
            "path escapes project or enters Git metadata")
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        mode, content = "120000", os.fsencode(os.readlink(path))
    else:
        require(stat.S_ISREG(info.st_mode), "unsupported file type")
        mode = "100755" if info.st_mode & stat.S_IXUSR else "100644"
        limit_error = f"{path!s} exceeds 32 MiB; reduce its size or exclude it via .gitignore"
        require(info.st_size <= MAX_FILE_BYTES, limit_error)
        with path.open("rb") as source:
            content = source.read(MAX_FILE_BYTES + 1)
        require(len(content) <= MAX_FILE_BYTES, limit_error)
    if SIGNATURE.search(content) or any(
        not PLACEHOLDER.match(m[1] or m[2]) and
        (m[1] or path.suffix not in {".py", ".js", ".ts", ".tsx", ".jsx"})
        for m in ASSIGNMENT.finditer(content)
    ):
        return None
    # Hash exactly the scanned bytes. Never let a filter or a second read substitute data.
    oid = git("hash-object", "-w", "--stdin", data=content).strip().decode()
    return f"{mode} {oid}"


def records(paths):
    return b"".join(os.fsencode(p) + b"\0" for p in paths)


def seed(index, head):
    git("read-tree", head or "--empty", index=index)
    require(not any(row.startswith(b"160000 ") for row in
                    git("ls-files", "--stage", "-z", index=index).split(b"\0")),
            "submodules require manual review")


def tree(index, entries, remove):
    if remove:
        git("update-index", "--force-remove", "-z", "--stdin", index=index, data=records(remove))
    if entries:
        git("update-index", "-z", "--index-info", index=index,
            data=records(f"{value}\t{name}" for name, value in entries.items()))
    return git("write-tree", index=index).strip().decode()


def snapshot(index, head, requested):
    seed(index, head)
    tracked = names(git("ls-files", "-z", index=index))
    paths = tracked | names(git("ls-files", "--others", "--exclude-standard", "-z", index=index))
    require(requested <= paths, "unknown or ignored delivery path")
    # check-ignore rejects Git's literal pathspec mode. Prefix names to neutralize ':'.
    ignored = set()
    if paths:
        output = git("check-ignore", "--no-index", "-z", "--stdin", index=index,
                     data=records("./" + p for p in paths), allowed=(0, 1))
        ignored = {name.removeprefix("./") for name in names(output)}
    entries = {}
    for name in sorted(paths):
        path = Path(name)
        if protected(path) or name in ignored:
            require(name not in requested, "protected or ignored delivery path")
            continue
        require(path.parent.resolve() == ROOT / path.parent, "symlinked parent directory")
        if not path.is_symlink() and (not path.exists() or path.is_dir()):
            require(name in tracked and not (name in requested and path.is_dir()),
                    "expected a file or tracked deletion")
            continue
        value = entry(path)
        if value:
            entries[name] = value
        else:
            require(name not in requested, "possible credential in delivery file")
    return tree(index, entries, tracked - entries.keys()), {
        name: entries[name] for name in requested if name in entries
    }


def commit(tree_id, parent, message):
    args = ["-p", parent] if parent else []
    return git("commit-tree", tree_id, *args, "-m", message).strip().decode()


def advance(ref, oid, old):
    git("update-ref", "--no-deref", ref, oid, old or "0" * len(oid))
    sys.stderr.write(f"{ref} {oid}\n")


def clean_index(index, head):
    for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
                   "rebase-apply", "sequencer"):
        require(not (META / marker).exists(), "Git operation in progress")
    seed(index, head)
    require(git("ls-files", "--stage", "-z") == git("ls-files", "--stage", "-z", index=index),
            "staged changes or conflicts; review manually")
    require(all(row.startswith(b"H ") for row in git("ls-files", "-v", "-z").split(b"\0") if row),
            "special index flags require manual review")
    return (META / "index").read_bytes() if (META / "index").exists() else None


def finish(index, initial, requested, before, message, progress):
    branch, head = initial
    require(branch.startswith("refs/heads/"), "delivery requires a local branch")
    original = clean_index(index, head)
    venv = ROOT / ".venv"
    env = os.environ.copy()
    env["PATH"] = f"{GATE_DIR}:{venv}/bin:/usr/local/bin:/usr/bin:/bin"
    env.pop("VIRTUAL_ENV", None)
    if (venv / "bin").is_dir():
        env["VIRTUAL_ENV"] = str(venv)
    for gate in GATES:
        save_progress(progress, gate=gate, outcome="running")
        try:
            subprocess.run([GATE_DIR / gate], env=env, check=True, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError):
            save_progress(progress, outcome="failed")
            raise
        save_progress(progress, outcome="passed")
    inspect_project()
    require(state() == initial, "HEAD changed during validation")
    after, entries = snapshot(index, head, requested)
    require(after == before, "project changed during validation")
    require(clean_index(index, head) == original, "index changed during validation")
    result = tree(index, entries, requested - entries.keys())
    require(result != (revision("HEAD^{tree}") if head else ""), "no delivery changes")
    oid = commit(result, head, message)
    # Cooperate with Git writers. Publish the prepared index only after branch CAS.
    lock = META / "index.lock"
    target = lock.open("xb")
    try:
        with target:
            target.write(index.read_bytes())
        save_progress(progress, gate="publication", outcome="pending", delivery=oid)
        require(state() == initial and clean_index(index, head) == original,
                "HEAD or index changed before delivery")
        advance(branch, oid, head)
        os.replace(lock, META / "index")
    except BaseException:
        lock.unlink(missing_ok=True)
        raise
    require(state() == (branch, oid), "HEAD changed after delivery")
    save_progress(progress, phase="delivered", outcome="delivered", head=oid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("checkpoint")
    commands.add_parser("status").add_argument("root", nargs="?", type=Path, default=ROOT)
    commands.add_parser("phase").add_argument("phase", choices=PHASES)
    delivery = commands.add_parser("finish")
    delivery.add_argument("-m", "--message", required=True)
    delivery.add_argument("paths", nargs="+")
    args = parser.parse_args()
    requested = set(getattr(args, "paths", []))
    for name in requested:
        path = Path(name)
        require(name and name != "." and str(path) == name and not path.is_absolute()
                and ".." not in path.parts and not re.search(r"[:*?\[\]\\\x00-\x1f]", name)
                and not protected(path), "expected literal project-relative file paths")
    project = os.environ.get("FACTORY_PROJECT", "")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", project), "invalid project")
    if args.action == "status":
        require(args.root.is_dir() and args.root.resolve() == args.root, "unsafe project")
        progress = load_progress(args.root, project)
        sys.stdout.write(report(progress) if progress else "No saved factory state.\n")
        return
    ref_name = project.replace(".", "%2E") if ".." in project or project.endswith((".", ".lock")) else project
    ref = f"refs/checkpoints/{ref_name}"
    if not META.is_dir():
        require(load_progress(ROOT, project) is None, "missing Git metadata")
    inspect_project()
    git("check-ref-format", ref)
    require(not git("symbolic-ref", "-q", ref, allowed=(0, 1)), "symbolic checkpoint ref")
    initial = state()
    previous = revision(ref)
    if previous:
        sys.stderr.write(f"Previous checkpoint: {previous}\n")
    check_reserved(initial[1])
    progress = load_progress(ROOT, project)
    if progress:
        sys.stderr.write(report(progress))
        require(progress["outcome"] != "pending", "publication pending")
        require(progress["head"] == (initial[1] or None), "HEAD changed since saved state")
    if args.action == "phase":
        require(progress, "checkpoint required before recording a phase")
        save_progress(progress, phase=args.phase, gate="none", outcome="in_progress", delivery=None)
        return
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        before, _ = snapshot(index, initial[1], requested)
        oid = commit(before, previous, "Factory checkpoint")
        require(state() == initial, "HEAD changed during checkpoint")
        advance(ref, oid, previous)
        exclude_progress()
        if not progress:
            progress = {"version": 1, "project": project, "head": initial[1] or None,
                        "phase": "intake", "gate": "none", "outcome": "in_progress", "delivery": None}
        progress["checkpoint"] = oid
        if requested:
            save_progress(progress, phase="qa", gate="none", outcome="in_progress", delivery=None)
            finish(index, initial, requested, before, args.message, progress)
        else:
            save_progress(progress)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f"factory-git: {error}; manual review required")
