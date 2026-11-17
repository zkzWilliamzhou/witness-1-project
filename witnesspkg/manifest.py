"""Manifest: schema validation, safe derivation, and the local import graph.

Authority for what gets executed. A missing declaration is a refusal, not a
default. Derived entries are marked `origin: derived` so a human can tell them
apart.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any

from .canonical import NORMALIZER_NAMES, canonical_bytes, sha256_bytes
from .errors import ManifestError, PathError, StateError
from .tree import safe_relpath

_ID = re.compile(r"^[a-z0-9_-]{1,64}$")
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_OUTPUT_POLICIES = frozenset({"exact", "normalized", "ignore"})
_NETWORK = frozenset({"deny", "allow"})

BASE_EXECUTABLES = frozenset({"python", "python3", "py"})
MAX_IMPORT_DEPTH = 6
MAX_DERIVED_ENTRIES = 32


def _self_executable_names() -> set[str]:
    name = os.path.basename(sys.executable or "python3")
    return {name, os.path.splitext(name)[0]}


@dataclass
class Entry:
    id: str
    argv: list[str]
    stdin: str = ""
    timeout_ms: int = 5000
    touches: list[str] = field(default_factory=list)
    env: list[str] = field(default_factory=list)
    network: str = "deny"
    outputs: dict[str, Any] = field(default_factory=dict)
    normalize: list[str] = field(default_factory=list)
    max_bytes: int = 1048576
    origin: str = "authored"

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "argv": list(self.argv),
            "stdin": self.stdin,
            "timeout_ms": self.timeout_ms,
            "touches": sorted(set(self.touches)),
            "env": sorted(set(self.env)),
            "network": self.network,
            "outputs": dict(self.outputs),
            "normalize": list(self.normalize),
            "max_bytes": self.max_bytes,
            "origin": self.origin,
        }


@dataclass
class Manifest:
    entries: list[Entry] = field(default_factory=list)
    executables: list[str] = field(default_factory=list)
    unverified_policy: str = "report"

    def to_json(self) -> dict[str, Any]:
        return {
            "version": 1,
            "executables": sorted(set(self.executables)),
            "unverified_policy": self.unverified_policy,
            "entries": [e.to_json() for e in self.entries],
        }

    def sha(self) -> str:
        return sha256_bytes(canonical_bytes(self.to_json()))

    def executable_names(self) -> set[str]:
        return BASE_EXECUTABLES | _self_executable_names() | set(self.executables)

    def all_touches(self) -> set[str]:
        result: set[str] = set()
        for entry in self.entries:
            result.update(entry.touches)
        return result


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ManifestError(message)


def _validate_entry(raw: Any, root: str, allowed: set[str], seen: set[str]) -> Entry:
    _require(isinstance(raw, dict), "each manifest entry must be an object")
    eid = raw.get("id")
    _require(isinstance(eid, str) and bool(_ID.match(eid)), "entry id is invalid")
    _require(eid not in seen, "entry ids must be unique")
    seen.add(eid)

    argv = raw.get("argv")
    _require(isinstance(argv, list) and len(argv) > 0, "argv must be a non-empty list")
    _require(all(isinstance(a, str) and a and "\x00" not in a for a in argv), "argv contains an invalid argument")
    _require(argv[0] in allowed, "executable is not in the allowlist")

    stdin = raw.get("stdin", "")
    _require(isinstance(stdin, str), "stdin must be a string")

    timeout = raw.get("timeout_ms")
    _require(isinstance(timeout, int) and not isinstance(timeout, bool) and 1 <= timeout <= 120000, "timeout_ms must be 1..120000")

    touches = raw.get("touches", [])
    _require(isinstance(touches, list) and all(isinstance(t, str) for t in touches), "touches must be a list of paths")
    touches = sorted({safe_relpath(root, t) for t in touches})

    env = raw.get("env", [])
    _require(isinstance(env, list) and all(isinstance(v, str) and _ENV_NAME.match(v) for v in env), "env must be a list of variable names")
    env = sorted(set(env))

    network = raw.get("network")
    _require(network in _NETWORK, "network must be 'deny' or 'allow'")

    outputs = raw.get("outputs")
    _require(isinstance(outputs, dict), "outputs must be declared")
    for key in ("stdout", "stderr", "exit"):
        _require(outputs.get(key) in _OUTPUT_POLICIES, f"outputs.{key} must be exact, normalized or ignore")
    files = outputs.get("files", [])
    _require(isinstance(files, list) and all(isinstance(f, str) for f in files), "outputs.files must be a list of paths")
    files = sorted({safe_relpath(root, f) for f in files})
    outputs = dict(outputs)
    outputs["files"] = files

    normalize = raw.get("normalize", [])
    _require(isinstance(normalize, list) and all(n in NORMALIZER_NAMES for n in normalize), "normalize contains an unknown rule")

    max_bytes = raw.get("max_bytes", 1048576)
    _require(isinstance(max_bytes, int) and not isinstance(max_bytes, bool) and 1 <= max_bytes <= 8388608, "max_bytes must be 1..8388608")

    origin = raw.get("origin", "authored")
    _require(origin in ("authored", "derived"), "origin is invalid")

    return Entry(
        id=eid,
        argv=list(argv),
        stdin=stdin,
        timeout_ms=timeout,
        touches=touches,
        env=env,
        network=network,
        outputs=outputs,
        normalize=list(dict.fromkeys(normalize)),
        max_bytes=max_bytes,
        origin=origin,
    )


def from_json(data: Any, root: str) -> Manifest:
    if not isinstance(data, dict):
        raise ManifestError("manifest must be a JSON object")
    if data.get("version") != 1:
        raise ManifestError("unsupported manifest version")
    extra = data.get("executables", [])
    if not isinstance(extra, list) or not all(isinstance(x, str) and x and "\x00" not in x for x in extra):
        raise ManifestError("executables must be a list of names")
    allowed = BASE_EXECUTABLES | _self_executable_names() | set(extra)
    raw_entries = data.get("entries", [])
    if not isinstance(raw_entries, list) or len(raw_entries) > MAX_DERIVED_ENTRIES:
        raise ManifestError("entries must be a bounded list")
    seen: set[str] = set()
    entries = [_validate_entry(raw, root, allowed, seen) for raw in raw_entries]
    policy = data.get("unverified_policy", "report")
    if policy not in ("report",):
        raise ManifestError("unverified_policy is invalid")
    return Manifest(entries=entries, executables=sorted(set(extra)), unverified_policy=policy)


def loads(raw: bytes | None, root: str) -> Manifest:
    """Parse manifest bytes. Shared by the Disk and Memory Store adapters so
    both produce the exact same error taxonomy."""
    if raw is None:
        raise StateError("manifest is missing") from None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise StateError("manifest is unreadable") from None
    return from_json(data, root)


def load(path: str, root: str) -> Manifest:
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except FileNotFoundError:
        raise StateError("manifest is missing") from None
    except OSError:
        raise StateError("manifest is unreadable") from None
    return loads(raw, root)


def _local_module_paths(root: str, module: str) -> list[str]:
    parts = module.split(".")
    candidates = [
        "/".join(parts) + ".py",
        "/".join(parts) + "/__init__.py",
    ]
    found = []
    for candidate in candidates:
        try:
            rel = safe_relpath(root, candidate)
        except PathError:
            continue
        if os.path.isfile(os.path.join(os.path.realpath(root), *rel.split("/"))):
            found.append(rel)
    return found


def derive_touches(root: str, script_rel: str) -> list[str]:
    """Walk local imports of a Python entry script with `ast`.

    Static approximation, explicitly NOT execution coverage. Bounded depth and
    a visited set keep it deterministic and cheap.
    """
    result: set[str] = {script_rel}
    queue: list[tuple[str, int]] = [(script_rel, 0)]
    visited: set[str] = set()
    while queue and len(result) <= 128:
        rel, depth = queue.pop(0)
        if rel in visited or depth > MAX_IMPORT_DEPTH:
            continue
        visited.add(rel)
        try:
            with open(os.path.join(os.path.realpath(root), *rel.split("/")), "rb") as handle:
                source = handle.read(1024 * 1024)
            tree = ast.parse(source.decode("utf-8", "replace"), filename=rel)
        except (OSError, SyntaxError, ValueError):
            continue
        modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
        for module in modules:
            for candidate in _local_module_paths(root, module):
                result.add(candidate)
                if candidate not in visited:
                    queue.append((candidate, depth + 1))
    return sorted(result)


def _parse_readme_commands(root: str) -> list[list[str]]:
    """Collect commands from fenced README blocks tagged `witness`."""
    import shlex

    commands: list[list[str]] = []
    for name in ("README.md", "README", "readme.md"):
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as handle:
                text = handle.read(2 * 1024 * 1024).decode("utf-8", "replace")
        except OSError:
            continue
        in_block = False
        tagged = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                if not in_block:
                    in_block = True
                    tagged = "witness" in stripped[3:].lower()
                else:
                    in_block = False
                    tagged = False
                continue
            if not in_block or not tagged:
                continue
            command = stripped.lstrip("$").strip()
            if not command or command.startswith("#"):
                continue
            try:
                argv = shlex.split(command, posix=True)
            except ValueError:
                continue
            if argv:
                commands.append(argv)
        break
    return commands[:MAX_DERIVED_ENTRIES]


def derive(root: str) -> Manifest:
    """Produce a Manifest without executing anything."""
    commands = _parse_readme_commands(root)
    entries: list[Entry] = []
    for index, argv in enumerate(commands, start=1):
        if argv[0] not in (BASE_EXECUTABLES | _self_executable_names()):
            # A native binary must be declared explicitly by a human.
            continue
        script = None
        for token in argv[1:]:
            if token.endswith(".py") and not token.startswith("-"):
                try:
                    script = safe_relpath(root, token)
                except PathError:
                    script = None
                break
        touches = derive_touches(root, script) if script else []
        eid = f"readme-{index:02d}"
        entries.append(
            Entry(
                id=eid,
                argv=argv,
                touches=touches,
                network="deny",
                outputs={"stdout": "normalized", "stderr": "normalized", "exit": "exact", "files": []},
                normalize=["line_endings", "ansi", "paths", "timestamps", "hex_addresses", "uuids"],
                origin="derived",
            )
        )
    return Manifest(entries=entries)
