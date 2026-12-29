#!/usr/bin/env python3
"""Local checkpoints and validated delivery for the mounted factory project."""

import argparse
import ctypes
import hashlib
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
TEMP_PARENT = Path("/tmp")
GIT_MODES = {b"100644": 0o644, b"100755": 0o755}
MAX_FILE_BYTES = 32 * 1024 * 1024
PHASES = ("intake", "design", "implementation", "qa")
GATES = ("oc-precommit", "oc-test")
MAX_STATE = 4096
LANDLOCK_CREATE_RULESET = 444
LANDLOCK_ADD_RULE = 445
LANDLOCK_RESTRICT_SELF = 446
LANDLOCK_CREATE_RULESET_VERSION = 1
LANDLOCK_RULE_PATH_BENEATH = 1
PR_SET_NO_NEW_PRIVS = 38
FS_EXECUTE = 1 << 0
FS_WRITE_FILE = 1 << 1
FS_READ_FILE = 1 << 2
FS_READ_DIR = 1 << 3
# ABI 3 handles all filesystem rights up to TRUNCATE, including REFER.
FS_ABI3 = (1 << 15) - 1
RUNTIME_DIRS = (
    "/usr", "/bin", "/lib", "/lib64", "/etc/ssl", "/etc/pki",
)
RUNTIME_FILES = (
    "/etc/ld.so.cache", "/etc/resolv.conf", "/etc/hosts", "/etc/host.conf",
    "/etc/nsswitch.conf", "/etc/gai.conf", "/etc/localtime", "/etc/passwd", "/etc/group",
    "/dev/zero", "/dev/random", "/dev/urandom",
)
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
    branch = os.fsdecode(git("symbolic-ref", "-q", "HEAD", allowed=(0, 1)).removesuffix(b"\n"))
    head = revision("HEAD")
    require(head or branch.startswith("refs/heads/"), "invalid HEAD")
    return branch, head


def valid_oid(oid, length):
    return (isinstance(oid, str) and len(oid) == length
            and re.fullmatch("[0-9a-f]+", oid) and int(oid, 16))


def validate_approval(approval, phase, gate, oid_length):
    error = "invalid factory approval"
    require(phase == "qa" and gate == "none" and isinstance(approval, dict)
            and approval.keys() == {"branch", "tree", "paths_sha256"}, error)
    branch, path_digest = approval["branch"], approval["paths_sha256"]
    require(isinstance(branch, str) and branch.startswith("refs/heads/") and "\0" not in branch
            and valid_oid(approval["tree"], oid_length)
            and isinstance(path_digest, str) and re.fullmatch("[0-9a-f]{64}", path_digest), error)
    try:
        git("check-ref-format", os.fsencode(branch))
    except ValueError:
        raise ValueError(error) from None


def validate(record, project):
    fields = {"version", "project", "phase", "gate", "outcome", "timestamp",
              "head", "checkpoint", "delivery"}
    error = "invalid factory state"
    require(isinstance(record, dict) and type(record.get("version")) is int
            and record["version"] in (1, 2), error)
    if record["version"] == 2:
        fields.add("approval")
    require(record.keys() == fields, error)
    require(record["project"] == project and type(record["timestamp"]) is int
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
        require(oid is None or valid_oid(oid, len(checkpoint)), error)
    require((record["delivery"] is not None) == (gate == "publication"), error)
    if phase == "delivered":
        require(record["head"] == record["delivery"], error)
    if record.get("approval") is not None:
        validate_approval(record["approval"], phase, gate, len(checkpoint))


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
    approval = record.get("approval")
    approved_tree = approval["tree"] if approval else "none"
    return (
        f"# Factory progress: {record['project']}\n\n"
        f"- Phase: {record['phase']}\n- Gate: {record['gate']}\n"
        f"- Outcome: {record['outcome']}\n- Updated (Unix seconds): {record['timestamp']}\n"
        f"- HEAD: {record['head'] or 'unborn'}\n- Checkpoint: {record['checkpoint']}\n"
        f"- Delivery: {record['delivery'] or 'none'}\n"
        + (f"- Approved tree: {approved_tree}\n" if record["version"] == 2 else "")
    )


def atomic_write(path, text):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as target:
            target.write(text)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp, path)
        # Persist the rename before proceeding with a consumed approval.
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        Path(temp).unlink(missing_ok=True)


def check_reserved(head):
    require(not git("ls-files", "-z", "--", ".factory")
            and not (head and git("ls-tree", "-z", head, "--", ".factory")),
            "tracked .factory collision")


def save_progress(record, **changes):
    record.setdefault("approval", None)
    record["version"] = 2
    record.update(changes, timestamp=int(time.time()))
    validate(record, os.environ["FACTORY_PROJECT"])
    serialized = json.dumps(record, sort_keys=True) + "\n"
    require(len(serialized.encode("utf-8")) <= MAX_STATE, "oversized factory state")
    check_reserved(revision("HEAD"))
    directory = ROOT / ".factory"
    directory.mkdir(mode=0o700, exist_ok=True)
    metadata(ROOT)
    atomic_write(directory / "state.json", serialized)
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


def materialize(candidate, tree_id):
    expected = {}
    for row in git("ls-tree", "-rzt", tree_id).split(b"\0"):
        if not row:
            continue
        header, name = row.split(b"\t", 1)
        mode, kind, oid = header.split()
        parts = os.fsdecode(name).split("/")
        require(all(p.lower() not in ("", ".", "..", ".git", ".factory") for p in parts),
                "unsafe candidate path")
        path = candidate.joinpath(*parts)
        require(path not in expected, "duplicate candidate path")
        expected[path] = mode, oid
        if (mode, kind) == (b"040000", b"tree"):
            path.mkdir()
        elif kind == b"blob" and mode in (*GIT_MODES, b"120000"):
            content = git("cat-file", "blob", oid.decode())
            if mode == b"120000":
                path.symlink_to(os.fsdecode(content))
            else:
                path.write_bytes(content)
                path.chmod(GIT_MODES[mode])
        else:
            raise ValueError(f"unsupported candidate entry: {os.fsdecode(name)!r}")
    for path, (mode, _) in expected.items():
        if mode == b"120000":
            target = Path(os.readlink(path))
            require(not target.is_absolute(), "absolute candidate symlink")
            position = path.parent
            for part in target.parts:
                # Check each step so a target cannot leave and then re-enter.
                position = (position / part).resolve()
                require(position.is_relative_to(candidate), "escaping candidate symlink")
            try:
                path.resolve(strict=True)
            except (FileNotFoundError, NotADirectoryError):
                pass  # An in-tree dangling link is still part of the Git tree.
            except (OSError, RuntimeError) as error:
                raise ValueError("unresolvable candidate symlink") from error
    return expected


def verify_candidate(candidate, expected):
    require(stat.S_ISDIR(candidate.lstat().st_mode), "candidate directory changed")
    seen = set()
    for base, dirs, files in os.walk(candidate, onerror=walk_error):
        for name in dirs + files:
            path = Path(base) / name
            reason = f"candidate changed during validation: {str(path.relative_to(candidate))!r}"
            require(path in expected, reason)
            seen.add(path)
            mode, oid = expected[path]
            attrs = path.lstat()
            if mode == b"040000":
                require(stat.S_ISDIR(attrs.st_mode), reason)
                continue
            digest = hashlib.sha1() if len(oid) == 40 else hashlib.sha256()
            if mode == b"120000":
                require(stat.S_ISLNK(attrs.st_mode), reason)
                content = os.fsencode(os.readlink(path))
                digest.update(b"blob %d\0" % len(content))
                digest.update(content)
            else:
                require(stat.S_ISREG(attrs.st_mode) and stat.S_IMODE(attrs.st_mode) == GIT_MODES[mode],
                        reason)
                digest.update(b"blob %d\0" % attrs.st_size)
                with path.open("rb") as source:
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(block)
            require(digest.hexdigest().encode() == oid, reason)
    require(seen == expected.keys(), "candidate entries removed during validation")


def validation_environment(scratch):
    home = scratch / "home"
    home.mkdir()
    tmp = scratch / "tmp"
    tmp.mkdir()
    return {
        **{name: os.environ[name] for name in ("OC_COV_THRESHOLD", "UV_OFFLINE") if name in os.environ},
        "PATH": f"{GATE_DIR}:/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "TMPDIR": str(tmp),
        "XDG_CACHE_HOME": str(scratch / "cache"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "UV_CACHE_DIR": str(scratch / "uv-cache"),
        "MYPY_CACHE_DIR": str(scratch / "mypy-cache"),
        "PYTHONPYCACHEPREFIX": str(scratch / "pycache"),
        "RUFF_CACHE_DIR": str(scratch / "ruff-cache"),
        "COVERAGE_FILE": str(scratch / ".coverage"),
        "OC_VALIDATION_SCRATCH": str(scratch),
    }


class LandlockPath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def landlock_check(result, action):
    if result < 0:
        raise OSError(f"Landlock {action}: {os.strerror(ctypes.get_errno())}")
    return result


def allow_path(libc, ruleset, path, rights, *, optional=False, directory=False):
    flags = os.O_PATH | os.O_CLOEXEC
    if directory:
        flags |= os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        if optional:
            return
        raise
    try:
        rule = LandlockPath(rights, fd)
        landlock_check(libc.syscall(LANDLOCK_ADD_RULE, ruleset, LANDLOCK_RULE_PATH_BENEATH,
                                   ctypes.byref(rule), 0), f"allow {path}")
    finally:
        os.close(fd)


def run_validation(command, candidate, scratch, env):
    require(sys.platform == "linux" and os.uname().machine in ("aarch64", "x86_64"),
            "Landlock requires x86-64 or AArch64 Linux")
    gate_dir = GATE_DIR.resolve(strict=True)
    require(not (gate_dir.is_relative_to(ROOT) or ROOT.is_relative_to(gate_dir)),
            "Landlock requires trusted gate code outside the workspace")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    libc.prctl.argtypes = [ctypes.c_int] + [ctypes.c_ulong] * 4
    abi = landlock_check(libc.syscall(LANDLOCK_CREATE_RULESET, None, ctypes.c_size_t(0),
                                     LANDLOCK_CREATE_RULESET_VERSION), "query ABI")
    require(abi >= 3, f"Landlock ABI 3 or later required (found {abi})")
    handled = ctypes.c_uint64(FS_ABI3)
    ruleset = landlock_check(libc.syscall(LANDLOCK_CREATE_RULESET, ctypes.byref(handled),
                                        ctypes.c_size_t(ctypes.sizeof(handled)), 0), "create ruleset")
    try:
        read_exec = FS_EXECUTE | FS_READ_FILE | FS_READ_DIR
        for path in RUNTIME_DIRS:
            allow_path(libc, ruleset, path, read_exec, optional=True)
        for path in RUNTIME_FILES:
            allow_path(libc, ruleset, path, FS_READ_FILE, optional=True)
        allow_path(libc, ruleset, "/dev/null", FS_READ_FILE | FS_WRITE_FILE)
        allow_path(libc, ruleset, gate_dir, read_exec, directory=True)
        for path in (candidate, scratch):
            allow_path(libc, ruleset, path, FS_ABI3, directory=True)

        def restrict_child():
            try:
                landlock_check(libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0), "set no-new-privileges")
                landlock_check(libc.syscall(LANDLOCK_RESTRICT_SELF, ruleset, 0), "restrict child")
            except OSError as error:
                try:
                    os.write(2, f"factory-git: {error}\n".encode())
                finally:
                    os._exit(125)

        # This helper is single-threaded. Apply the rules after fork, before exec.
        # Only stdio survives exec; the ruleset fd and all other descriptors close.
        subprocess.run(command, cwd=candidate, env=env, check=True, stdin=subprocess.DEVNULL,
                       close_fds=True, preexec_fn=restrict_child)
    finally:
        os.close(ruleset)


def validate_candidate(work, tree_id, progress):
    candidate, scratch = work / "candidate", work / "scratch"
    for gate in GATES:
        save_progress(progress, gate=gate, outcome="running")
        try:
            if gate == GATES[0]:
                candidate.mkdir()
                scratch.mkdir()
                env = validation_environment(scratch)
                expected = materialize(candidate, tree_id)
                run_validation([GATE_DIR / "oc-bootstrap", "--validation"], candidate, scratch, env)
                verify_candidate(candidate, expected)
            run_validation([GATE_DIR / gate], candidate, scratch, env)
            verify_candidate(candidate, expected)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            save_progress(progress, outcome="failed")
            raise
        save_progress(progress, outcome="passed")


def prepare_delivery(index, delivery_index, head, requested):
    before, entries = snapshot(index, head, requested)
    seed(delivery_index, head)
    result = tree(delivery_index, entries, requested - entries.keys())
    if head:
        # A file/directory collision in the index can implicitly remove an entry.
        changed = names(git("diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                            "-r", "-z", head, result))
        require(changed <= requested, "candidate would change an unselected path")
    else:
        changed = entries.keys()
    require(changed, "no delivery changes")
    return before, result


def checkpoint(ref, previous, initial, before, progress):
    oid = commit(before, previous, "Factory checkpoint")
    require(state() == initial, "HEAD changed during checkpoint")
    advance(ref, oid, previous)
    exclude_progress()
    save_progress(progress, checkpoint=oid, approval=None)


def finish(work, initial, requested, result, before, original, message, progress):
    branch, head = initial
    index = work / "index"
    validate_candidate(work, result, progress)
    inspect_project()
    require(state() == initial, "HEAD changed during validation")
    after, _ = snapshot(index, head, requested)
    require(after == before, "project changed during validation")
    require(clean_index(index, head) == original, "index changed during validation")
    oid = commit(result, head, message)
    # Cooperate with Git writers. Publish the prepared index only after branch CAS.
    lock = META / "index.lock"
    target = lock.open("xb")
    try:
        with target:
            target.write((work / "delivery-index").read_bytes())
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


def delivery_command(args, work, initial, requested, ref, previous, progress):
    branch, head = initial
    require(progress and previous and progress["checkpoint"] == previous,
            "matching factory checkpoint required before delivery")
    require(branch.startswith("refs/heads/"), "delivery requires a local branch")
    require(progress["phase"] == "qa", "QA phase required before delivery")
    baseline = head or "unborn"
    path_digest = hashlib.sha256(records(sorted(requested, key=os.fsencode))).hexdigest()
    approval = progress.get("approval")
    if args.action == "finish":
        require(approval, "delivery approval required")
        require(approval["branch"] == branch and approval["paths_sha256"] == path_digest,
                "delivery branch or paths do not match approval")
    elif args.action == "approve":
        require((args.branch, args.head) == (branch, baseline),
                "branch or HEAD does not match review")
    require(progress["gate"] == "none", "record QA phase after reviewing the previous gate")

    index = work / "index"
    delivery_index = work / "delivery-index"
    original = clean_index(index, head)
    before, result = prepare_delivery(index, delivery_index, head, requested)
    if args.action == "approve":
        require(result == args.tree, "candidate tree does not match review")
    elif args.action == "finish":
        require(result == approval["tree"], "candidate tree does not match approval")
    require(clean_index(index, head) == original and state() == initial,
            "branch, HEAD or index changed while preparing delivery")

    if args.action == "review":
        print(json.dumps({"project": progress["project"], "branch": branch,
                          "head": baseline, "tree": result}, sort_keys=True))
    elif args.action == "approve":
        save_progress(progress, approval={"branch": branch, "tree": result, "paths_sha256": path_digest})
    else:
        # Clear approval durably before any checkpoint or validation work.
        save_progress(progress, approval=None)
        checkpoint(ref, previous, initial, before, progress)
        finish(work, initial, requested, result, before, original, args.message, progress)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("checkpoint")
    commands.add_parser("status").add_argument("root", nargs="?", type=Path, default=ROOT)
    commands.add_parser("phase").add_argument("phase", choices=PHASES)
    commands.add_parser("review").add_argument("paths", nargs="+")
    approve = commands.add_parser("approve")
    approve.add_argument("--branch", required=True)
    approve.add_argument("--head", required=True)
    approve.add_argument("--tree", required=True)
    approve.add_argument("paths", nargs="+")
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
        require(args.action == "checkpoint", "checkpoint required")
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
        save_progress(progress, phase=args.phase, gate="none", outcome="in_progress",
                      delivery=None, approval=None)
        return
    temp_parent = TEMP_PARENT.resolve()
    require(not temp_parent.is_relative_to(ROOT), "unsafe factory temporary directory")
    with tempfile.TemporaryDirectory(prefix="factory-", dir=temp_parent) as tmp:
        work = Path(tmp)
        if args.action == "checkpoint":
            before, _ = snapshot(work / "index", initial[1], requested)
            if not progress:
                progress = {"project": project, "head": initial[1] or None,
                            "phase": "intake", "gate": "none", "outcome": "in_progress", "delivery": None}
            checkpoint(ref, previous, initial, before, progress)
            return
        delivery_command(args, work, initial, requested, ref, previous, progress)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"factory-git: {error}; manual review required")
