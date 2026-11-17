"""Store — the deep module that owns `.witness/` state.

Interface (small): read(name), write(name, obj), manifest(), receipt(),
tree(), report(), integrity_problems(receipt). Callers never construct a
`.witness/` path, open a state file, or choose the encoding.

Two concrete adapters satisfy the Store seam:
  * DiskStore  — production; atomic temp+fsync+os.replace.
  * MemoryStore — required boundary for the behaviour-preservation and
    tamper contract tests. Not a mock: it implements the same interface.

Deletion test (recorded in docs/04-architecture.md before the refactor):
delete this module and path construction, atomic writes, schema validation
and integrity logic reappear across four cli.py commands. Complexity does
not vanish; it reappears. The module is earning its keep.
"""

from __future__ import annotations

import json
import os
from typing import Any

from .canonical import canonical_bytes
from .errors import StateError, UsageError
from .manifest import Manifest, load as load_manifest_path, loads as load_manifest_bytes
from .receipt import chain_problems
from .tree import TreeSnapshot, write_atomic

STATE_NAMES = frozenset(
    {"manifest.json", "tree.json", "receipt.json", "report.json"}
)


def _read_json(path: str) -> Any:
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
        return json.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        raise StateError("state file is missing") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise StateError("state file is unreadable") from None


def _write_json(path: str, obj: Any) -> None:
    write_atomic(path, canonical_bytes(obj) + b"\n")


class Store:
    """Interface. `root` is always the canonical real path."""

    def __init__(self, root: str) -> None:
        self.root = os.path.realpath(root)

    # -- primitive seam -------------------------------------------------
    def path(self, name: str) -> str:
        raise NotImplementedError

    def ensure(self) -> None:
        raise NotImplementedError

    def read(self, name: str) -> Any:
        raise NotImplementedError

    def write(self, name: str, obj: Any) -> None:
        raise NotImplementedError

    def manifest(self) -> Manifest:
        raise NotImplementedError

    # -- deep behaviour: callers get these for free -----------------------
    def receipt(self) -> dict[str, Any]:
        data = self.read("receipt.json")
        if not isinstance(data, dict):
            raise StateError("receipt is not an object")
        return data

    def tree(self) -> TreeSnapshot:
        return TreeSnapshot.from_json(self.read("tree.json"))

    def report(self) -> dict[str, Any]:
        data = self.read("report.json")
        if not isinstance(data, dict):
            raise StateError("saved report is not an object")
        return data

    def integrity_problems(self, receipt: dict[str, Any]) -> list[str]:
        return chain_problems(receipt)


class DiskStore(Store):
    """Production adapter. Delegates to the same primitives the v1 CLI used,
    so observable behaviour is byte-identical."""

    def path(self, name: str) -> str:
        if name not in STATE_NAMES:
            raise UsageError("unknown state file")
        return os.path.join(self.root, ".witness", name)

    def ensure(self) -> None:
        os.makedirs(os.path.join(self.root, ".witness"), exist_ok=True)

    def read(self, name: str) -> Any:
        return _read_json(self.path(name))

    def write(self, name: str, obj: Any) -> None:
        self.ensure()
        _write_json(self.path(name), obj)

    def manifest(self) -> Manifest:
        return load_manifest_path(self.path("manifest.json"), self.root)


class MemoryStore(Store):
    """Second concrete adapter. Holds canonical JSON bytes in memory and
    reproduces the DiskStore error taxonomy exactly."""

    def __init__(self, root: str) -> None:
        super().__init__(root)
        self._bytes: dict[str, bytes] = {}

    def path(self, name: str) -> str:
        if name not in STATE_NAMES:
            raise UsageError("unknown state file")
        return f"<memory>/{name}"

    def ensure(self) -> None:
        return None

    def read(self, name: str) -> Any:
        if name not in self._bytes:
            raise StateError("state file is missing")
        raw = self._bytes[name]
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise StateError("state file is unreadable") from None

    def write(self, name: str, obj: Any) -> None:
        self._bytes[name] = canonical_bytes(obj) + b"\n"

    def manifest(self) -> Manifest:
        return load_manifest_bytes(self._bytes.get("manifest.json"), self.root)

    def seed(self, name: str, obj: Any) -> None:
        self.write(name, obj)


def read_receipt_file(path: str) -> dict[str, Any]:
    """Read a receipt at an arbitrary path (used by `diff`, outside root)."""
    if not path or "\x00" in path or os.path.islink(path) or not os.path.isfile(path):
        raise UsageError("receipt path is not a readable file")
    data = _read_json(path)
    if not isinstance(data, dict):
        raise StateError("receipt is not an object")
    return data


def make_store(root: str) -> Store:
    return DiskStore(root)


# v1 compatibility: the names the CLI used before the refactor. Kept so any
# external caller still gets identical bytes; no CLI command uses them now.
read_json = _read_json
write_json = _write_json
