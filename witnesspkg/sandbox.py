"""Sandbox execution: a private copy of the tree, restricted env, hard limits.

A command failure is DATA (status: inconclusive), never an exception. Nothing
in this module writes outside its temp root.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
from typing import Any

from . import TOOL_VERSION
from .canonical import sha256_bytes
from .errors import ManifestError, PathError
from .manifest import Entry, _self_executable_names
from .tree import TreeSnapshot, safe_join, safe_relpath

_GUARD_SOURCE = '''\
# Installed by witness. Best-effort: only affects Python processes.
import socket as _witness_socket
def _witness_denied(*_a, **_k):
    raise OSError("witness: network denied")
_witness_socket.socket = _witness_denied
_witness_socket.create_connection = _witness_denied
'''

_MEMORY_LIMIT = 512 * 1024 * 1024
# RLIMIT_FSIZE is deliberately independent of entry.max_bytes. Tying it to the
# output cap lets the kernel SIGXFSZ a child before our own read(cap+1) can
# observe the truncation, which would turn an incomplete run into "ok".
_FS_LIMIT = 64 * 1024 * 1024
_NOFILE_LIMIT = 64
_READ_CHUNK = 1024 * 1024


def _python_names() -> set[str]:
    return {"python", "python3", "py"} | _self_executable_names()


def _copy_regular(src: str, dst: str, executable: bool) -> None:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(src, flags)
    try:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with os.fdopen(os.dup(fd), "rb") as reader, open(dst, "wb") as writer:
            while True:
                chunk = reader.read(_READ_CHUNK)
                if not chunk:
                    break
                writer.write(chunk)
    finally:
        os.close(fd)
    os.chmod(dst, 0o755 if executable else 0o644)


def _make_limits(entry: Entry):
    """Return a preexec_fn on POSIX, or None. Never raises on missing resource."""
    try:
        import resource
    except ImportError:
        return None

    cpu = max(1, entry.timeout_ms // 1000 + 1)

    def apply_limits() -> None:
        for limit, value in (
            ("RLIMIT_CPU", (cpu, cpu + 1)),
            ("RLIMIT_FSIZE", (_FS_LIMIT, _FS_LIMIT)),
            ("RLIMIT_AS", (_MEMORY_LIMIT, _MEMORY_LIMIT)),
            ("RLIMIT_NOFILE", (_NOFILE_LIMIT, _NOFILE_LIMIT)),
        ):
            try:
                resource.setrlimit(getattr(resource, limit), value)
            except (OSError, ValueError, AttributeError):
                pass

    return apply_limits


def _child_env(entry: Entry, tmp: str) -> tuple[dict[str, str], dict[str, str]]:
    env: dict[str, str] = {
        "PATH": os.path.dirname(sys.executable) or os.defpath,
        "LANG": "C",
        "LC_ALL": "C",
        "TZ": "UTC",
        "PYTHONHASHSEED": "0",
        "PYTHONPATH": tmp,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8:surrogateescape",
        "HOME": tmp,
        "WITNESS_NETWORK_DENY": "1" if entry.network == "deny" else "0",
    }
    env_values: dict[str, str] = {}
    for name in entry.env:
        value = os.environ.get(name)
        if value is not None:
            env[name] = value
            env_values[name] = value
    return env, env_values


def _resolve_argv(entry: Entry) -> list[str]:
    argv = list(entry.argv)
    if argv[0] in _python_names():
        argv[0] = sys.executable
    else:
        found = shutil.which(argv[0])
        if found:
            argv[0] = found
    return argv


def _decode(data: bytes) -> str:
    return data.decode("utf-8", "surrogateescape")


def _read_capped(handle, cap: int) -> tuple[bytes, bool]:
    handle.seek(0)
    data = handle.read(cap + 1)
    truncated = len(data) > cap
    return data[:cap], truncated


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, ProcessLookupError, AttributeError):
        try:
            proc.kill()
        except OSError:
            pass


def run(entry: Entry, root: str, snapshot: TreeSnapshot) -> dict[str, Any]:
    """Execute one Entry. Always returns a dict; never raises for command failure."""
    root_real = os.path.realpath(root)
    tmp = tempfile.mkdtemp(prefix="witness-run-")
    observation: dict[str, Any] = {
        "id": entry.id,
        "argv": list(entry.argv),
        "status": "inconclusive",
        "exit_code": None,
        "stdout": "",
        "stderr": "",
        "files": {},
        "redaction_input": {},
        "path_replacements": {tmp: "$ROOT", root_real: "$ROOT"},
        "reason": "",
        "truncated": False,
        "normalizers": list(entry.normalize),
        "policy": dict(entry.outputs),
        "network": entry.network,
        "tool_version": TOOL_VERSION,
    }
    try:
        for rel, info in sorted(snapshot.files.items()):
            clean = safe_relpath(root, rel)
            src = safe_join(root, clean)
            dst = os.path.join(tmp, *clean.split("/"))
            _copy_regular(src, dst, bool(info.get("exec")))

        if entry.network == "deny":
            with open(os.path.join(tmp, "sitecustomize.py"), "w", encoding="utf-8") as guard:
                guard.write(_GUARD_SOURCE)

        env, env_values = _child_env(entry, tmp)
        observation["redaction_input"] = env_values
        argv = _resolve_argv(entry)
        limits = _make_limits(entry)
        timeout_s = entry.timeout_ms / 1000.0
        out_f = tempfile.TemporaryFile()
        err_f = tempfile.TemporaryFile()
        try:
            try:
                proc = subprocess.Popen(
                    argv,
                    cwd=tmp,
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=out_f,
                    stderr=err_f,
                    shell=False,
                    start_new_session=True,
                    preexec_fn=limits,
                )
            except (OSError, ValueError) as exc:
                observation["reason"] = "spawn-failed"
                observation["stderr"] = "witness: could not start the declared command"
                return observation
            timed_out = False
            try:
                proc.communicate(input=entry.stdin.encode("utf-8", "surrogateescape"), timeout=timeout_s)
            except subprocess.TimeoutExpired:
                timed_out = True
                _kill_group(proc)
                try:
                    proc.communicate(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            out_bytes, out_truncated = _read_capped(out_f, entry.max_bytes)
            err_bytes, err_truncated = _read_capped(err_f, entry.max_bytes)
            observation["stdout"] = _decode(out_bytes)
            observation["stderr"] = _decode(err_bytes)
            observation["exit_code"] = int(proc.returncode if proc.returncode is not None else -1)
            observation["truncated"] = bool(out_truncated or err_truncated)
            if timed_out:
                observation["reason"] = "timeout"
                return observation
            # A negative returncode means the child was killed by a signal
            # (SIGXFSZ, SIGKILL, SIGSEGV, ...). Its output is incomplete even
            # when it happens to be shorter than the cap.
            if observation["exit_code"] < 0:
                observation["reason"] = "signal"
                return observation
            if observation["truncated"]:
                observation["reason"] = "output-truncated"
                return observation

            captured: dict[str, dict[str, Any]] = {}
            for rel in entry.outputs.get("files", []):
                clean = safe_relpath(root, rel)
                target = os.path.join(tmp, *clean.split("/"))
                if not os.path.isfile(target) or os.path.islink(target):
                    observation["reason"] = "missing-output"
                    observation["files"] = captured
                    return observation
                try:
                    with open(target, "rb") as handle:
                        data = handle.read(entry.max_bytes + 1)
                except OSError:
                    observation["reason"] = "unreadable-output"
                    return observation
                if len(data) > entry.max_bytes:
                    observation["reason"] = "output-truncated"
                    observation["files"] = captured
                    return observation
                captured[clean] = {
                    "sha": sha256_bytes(data),
                    "size": len(data),
                    "text": _decode(data),
                }
            observation["files"] = captured
            observation["status"] = "ok"
            return observation
        finally:
            out_f.close()
            err_f.close()
    except (PathError, ManifestError):
        raise
    except Exception:
        # Deliberately generic: no exception internals may reach the report.
        observation["reason"] = "sandbox-failure"
        observation["stderr"] = "witness: sandbox could not complete the run"
        return observation
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
