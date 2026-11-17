"""Tree Snapshot: a deterministic, content-hashed inventory of the Root.

Symlinks are recorded, never followed. `.witness/` and `.git/` are excluded
so state files cannot invalidate the receipt that describes them.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from typing import Any

from .canonical import canonical_bytes, sha256_bytes, sha256_obj
from .errors import LimitError, PathError, RootError

MAX_FILES = 20000
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_SINGLE_FILE = 16 * 1024 * 1024
_CHUNK = 1024 * 1024

EXCLUDED_DIRS = frozenset({".witness", ".git"})

# Unicode look-alikes for '/' must not be usable as separators.
_BAD_SEPARATORS = ("\u2215", "\uff0f", "\u2044", "\u29f8")
_WINDOWS_DRIVE = __import__("re").compile(r"^[A-Za-z]:[\\/]")


def safe_relpath(root: str, candidate: str) -> str:
    """Validate a repository-relative path and return its posix form.

    Rejects absolute paths, parent traversal, NULs, backslashes, unicode
    separator look-alikes, drive prefixes, empty components, and any target
    that resolves outside the canonical root (including through symlinks).
    """
    if not isinstance(candidate, str) or not candidate:
        raise PathError("path is empty")
    if "\x00" in candidate:
        raise PathError("path contains a NUL byte")
    # Surrogateescape bytes can round-trip into raw filesystem names on POSIX
    # and become ambiguous on Windows. Refuse them rather than guess.
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in candidate):
        raise PathError("path contains a surrogate code point")
    if "\\" in candidate:
        raise PathError("path contains a backslash separator")
    for sep in _BAD_SEPARATORS:
        if sep in candidate:
            raise PathError("path contains a unicode separator look-alike")
    if _WINDOWS_DRIVE.match(candidate) or candidate.startswith("//"):
        raise PathError("path looks absolute")
    if os.path.isabs(candidate):
        raise PathError("path is absolute")

    normal = candidate.replace("/", os.sep)
    parts = normal.split(os.sep)
    if any(p in ("", ".", "..") for p in parts):
        raise PathError("path has an empty, '.' or '..' component")

    posix = "/".join(parts)
    root_real = os.path.realpath(root)
    target_real = os.path.realpath(os.path.join(root_real, *parts))
    try:
        if os.path.commonpath([root_real, target_real]) != root_real:
            raise PathError("path escapes the root")
    except ValueError:
        raise PathError("path is on a different drive") from None
    return posix


def safe_join(root: str, candidate: str) -> str:
    """Return an absolute path inside root for a validated relative path."""
    rel = safe_relpath(root, candidate)
    return os.path.join(os.path.realpath(root), *rel.split("/"))


def _read_regular(path: str) -> tuple[str, int, bool]:
    """Hash a file via a descriptor, refusing symlinks and non-regular files."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise PathError("path is not a regular file")
        if info.st_size > MAX_SINGLE_FILE:
            raise LimitError("a single file exceeds the size limit")
        digest = __import__("hashlib").sha256()
        total = 0
        with os.fdopen(os.dup(fd), "rb") as handle:
            while True:
                chunk = handle.read(_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
                total += len(chunk)
        executable = bool(info.st_mode & stat.S_IXUSR)
        return digest.hexdigest(), total, executable
    finally:
        os.close(fd)


@dataclass
class TreeSnapshot:
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    symlinks: list[str] = field(default_factory=list)
    root_hash: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "version": 1,
            "files": self.files,
            "symlinks": sorted(set(self.symlinks)),
            "root_hash": self.root_hash,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "TreeSnapshot":
        return cls(
            files=dict(data.get("files", {})),
            symlinks=list(data.get("symlinks", [])),
            root_hash=str(data.get("root_hash", "")),
        )

    def computed_root(self) -> str:
        return sha256_obj({"files": self.files, "symlinks": sorted(set(self.symlinks))})


def scan(root: str) -> TreeSnapshot:
    if not os.path.isdir(root):
        raise RootError("root is not a directory")
    root_real = os.path.realpath(root)
    files: dict[str, dict[str, Any]] = {}
    symlinks: list[str] = []
    total = 0
    stack = [root_real]

    while stack:
        current = stack.pop()
        try:
            entries = sorted(os.scandir(current), key=lambda e: e.name)
        except OSError as exc:
            raise RootError("cannot list a directory") from exc
        for entry in entries:
            rel = os.path.relpath(entry.path, root_real).replace(os.sep, "/")
            try:
                if entry.is_symlink():
                    symlinks.append(rel)
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name in EXCLUDED_DIRS:
                        continue
                    stack.append(entry.path)
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError as exc:
                raise RootError("cannot stat an entry") from exc

            if len(files) >= MAX_FILES:
                raise LimitError("repository has too many files")
            digest, size, executable = _read_regular(entry.path)
            total += size
            if total > MAX_TOTAL_BYTES:
                raise LimitError("repository exceeds the total size limit")
            files[rel] = {"sha": digest, "size": size, "exec": executable}

    snapshot = TreeSnapshot(files=files, symlinks=sorted(set(symlinks)))
    snapshot.root_hash = snapshot.computed_root()
    return snapshot


def diff(old: TreeSnapshot, new: TreeSnapshot) -> list[dict[str, str]]:
    """Changed paths, excluding state under `.witness/`."""
    changes: list[dict[str, str]] = []
    for path in sorted(set(old.files) | set(new.files)):
        if path == ".witness" or path.startswith(".witness/"):
            continue
        before = old.files.get(path)
        after = new.files.get(path)
        if before is None:
            changes.append({"path": path, "change": "added"})
        elif after is None:
            changes.append({"path": path, "change": "deleted"})
        elif before != after:
            changes.append({"path": path, "change": "modified"})
    return changes


def write_atomic(path: str, data: bytes) -> None:
    """Atomic replacement: temp file in the same directory, fsync, replace."""
    import tempfile

    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".witness-tmp-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        try:
            dir_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def hash_file(path: str) -> tuple[str, int]:
    digest, size, _ = _read_regular(path)
    return digest, size


def sha256_file_bytes(data: bytes) -> str:
    return sha256_bytes(canonical_bytes(data.decode("utf-8", "surrogateescape")))
