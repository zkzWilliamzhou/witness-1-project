"""Receipts: redacted, canonicalised, hash-chained evidence bundles.

Pure module. No filesystem access, no subprocess, no clock. Two runs against
the same tree produce byte-identical receipts.
"""

from __future__ import annotations

import os
import platform
import sys
from typing import Any

from . import TOOL_VERSION
from .canonical import (
    NORMALIZERS_VERSION,
    ZERO_HASH,
    canonical_bytes,
    normalize_output,
    sha256_bytes,
    sha256_obj,
    sha256_text,
)
from .errors import IntegrityError
from .manifest import Manifest
from .tree import TreeSnapshot


def env_fingerprint(manifest: Manifest) -> str:
    """Hash of the pinned execution identity. Contains no raw values or paths."""
    declared = {}
    for entry in manifest.entries:
        for name in entry.env:
            value = os.environ.get(name)
            declared[name] = sha256_text(value) if value is not None else None
    payload = {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "os": platform.system(),
        "machine": platform.machine(),
        "fs_encoding": sys.getfilesystemencoding(),
        "lang": "C",
        "lc_all": "C",
        "tz": "UTC",
        "pythonhashseed": "0",
        "tool_version": TOOL_VERSION,
        "normalizers_version": NORMALIZERS_VERSION,
        "declared_env": declared,
    }
    return sha256_obj(payload)


def _prepare_text(
    raw: str,
    policy: str,
    normalizers: list[str],
    env_values: dict[str, str],
    path_replacements: dict[str, str],
) -> tuple[dict[str, str], list[str], list[str], list[str]]:
    """Returns (output_record, redaction_rules, applied_normalizers, ignored)."""
    if policy == "ignore":
        return {"text": "", "sha": sha256_text("")}, [], [], ["ignored"]
    redacted, rules = _redact_only(raw, env_values)
    applied: list[str] = []
    if policy == "normalized":
        from .canonical import apply_normalizers, NORMALIZER_NAMES

        applied = [n for n in NORMALIZER_NAMES if n in set(normalizers)]
        redacted = apply_normalizers(redacted, applied, path_replacements)
    return {"text": redacted, "sha": sha256_text(redacted)}, rules, applied, []


def _redact_only(text: str, env_values: dict[str, str]) -> tuple[str, list[str]]:
    from .canonical import redact

    return redact(text, env_values)


def build_entry(observation: dict[str, Any], prev: str) -> dict[str, Any]:
    policy = observation.get("policy", {})
    normalizers = observation.get("normalizers", [])
    env_values = observation.get("redaction_input", {})
    paths = observation.get("path_replacements", {})

    stdout, rules_out, applied_out, ignored_out = _prepare_text(
        observation.get("stdout", ""), policy.get("stdout", "exact"), normalizers, env_values, paths
    )
    stderr, rules_err, applied_err, ignored_err = _prepare_text(
        observation.get("stderr", ""), policy.get("stderr", "exact"), normalizers, env_values, paths
    )

    ignored: list[str] = []
    if ignored_out:
        ignored.append("stdout")
    if ignored_err:
        ignored.append("stderr")
    if policy.get("exit") == "ignore":
        ignored.append("exit")

    files = {
        rel: {"sha": info["sha"], "size": info["size"]}
        for rel, info in sorted(observation.get("files", {}).items())
    }

    core: dict[str, Any] = {
        "id": observation["id"],
        "argv": list(observation["argv"]),
        "stdin_sha": sha256_text(observation.get("stdin_text", "")),
        "policy": dict(policy),
        "normalizers": list(applied_out or applied_err or normalizers),
        "redaction_rules": sorted(set(rules_out) | set(rules_err)),
        "status": observation.get("status", "inconclusive"),
        "exit_code": observation.get("exit_code"),
        "reason": observation.get("reason", ""),
        "stdout": stdout,
        "stderr": stderr,
        "files": files,
        "ignored_fields": sorted(ignored),
        "network": observation.get("network", "deny"),
        "tool_version": observation.get("tool_version", TOOL_VERSION),
    }
    digest = sha256_bytes(canonical_bytes(core) + prev.encode("ascii"))
    core["prev"] = prev
    core["hash"] = digest
    return core


def build(
    observations: list[dict[str, Any]],
    manifest: Manifest,
    snapshot: TreeSnapshot,
    fingerprint: str,
) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    prev = ZERO_HASH
    for observation in observations:
        entry = build_entry(observation, prev)
        entries.append(entry)
        prev = entry["hash"]
    receipt = {
        "version": 1,
        "tool_version": TOOL_VERSION,
        "manifest_sha": manifest.sha(),
        "tree_root": snapshot.root_hash,
        "env_fingerprint": fingerprint,
        "normalizers_version": NORMALIZERS_VERSION,
        "entries": entries,
    }
    receipt["root"] = compute_root(receipt)
    return receipt


def compute_root(receipt: dict[str, Any]) -> str:
    payload = {
        "version": receipt["version"],
        "tool_version": receipt["tool_version"],
        "manifest_sha": receipt["manifest_sha"],
        "tree_root": receipt["tree_root"],
        "env_fingerprint": receipt["env_fingerprint"],
        "normalizers_version": receipt["normalizers_version"],
        "entries": [e["hash"] for e in receipt.get("entries", [])],
    }
    return sha256_obj(payload)


def chain_problems(receipt: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if receipt.get("version") != 1:
        problems.append("unsupported receipt version")
    prev = ZERO_HASH
    for index, entry in enumerate(receipt.get("entries", [])):
        if entry.get("prev") != prev:
            problems.append(f"entry {index}: prev link broken")
        body = {k: v for k, v in entry.items() if k not in ("prev", "hash")}
        expected = sha256_bytes(canonical_bytes(body) + prev.encode("ascii"))
        if entry.get("hash") != expected:
            problems.append(f"entry {index}: hash mismatch")
        prev = entry.get("hash", ZERO_HASH)
    if receipt.get("root") != compute_root(receipt):
        problems.append("receipt root mismatch")
    return problems


def require_valid(
    receipt: dict[str, Any],
    tree_root: str,
    manifest_sha: str,
    fingerprint: str,
) -> None:
    problems = chain_problems(receipt)
    if receipt.get("tree_root") != tree_root:
        problems.append("tree root mismatch")
    if receipt.get("manifest_sha") != manifest_sha:
        problems.append("manifest hash mismatch")
    if receipt.get("env_fingerprint") != fingerprint:
        problems.append("environment fingerprint mismatch")
    if problems:
        raise IntegrityError("receipt failed integrity verification")
