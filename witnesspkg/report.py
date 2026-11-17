"""Human and machine renderers, derived from the SAME verdict object.

There is deliberately no single PASS/SAFE line. Every bucket is printed even
when empty.
"""

from __future__ import annotations

from typing import Any

from .canonical import canonical_bytes
from .errors import EXIT_NAMES

DISCLAIMER = (
    "witness does not prove correctness, security, absence of defects, production "
    "readiness, or equivalence outside the declared commands. Identical outputs do "
    "not establish semantic correctness. A green result must never replace tests, "
    "review, or threat modelling."
)


def render(verdict: dict[str, Any], as_json: bool = False) -> tuple[bytes, int]:
    if as_json:
        return canonical_bytes(verdict) + b"\n", int(verdict["exit_code"])

    lines: list[str] = []
    add = lines.append
    add(f"witness {verdict['tool_version']} - observable behaviour receipt comparison")
    add(f"manifest     {verdict['manifest_sha']}")
    add(f"tree         {verdict['tree_root_locked']} -> {verdict['tree_root_current']}")
    add(f"env          {verdict['env_fingerprint_locked']} -> {verdict['env_fingerprint_current']}")
    add(f"normalizers  {verdict['normalizers_version']}")
    add("")

    drift = verdict["observed"]
    add(f"unchanged ({len(verdict['unchanged'])}):")
    for eid in verdict["unchanged"]:
        add(f"  - {eid}")
    add("")
    add(f"drift ({len(drift)}):")
    for item in drift:
        add(f"  - {item['id']}: {' '.join(item['argv'])}")
        add(f"      changed: {', '.join(item['fields'])}")
        add(f"      before {item['before_sha']}")
        add(f"      after  {item['after_sha']}")
    add("")
    add(f"inconclusive ({len(verdict['inconclusive'])}):")
    for item in verdict["inconclusive"]:
        add(f"  - {item['kind']}: {item['detail']}")
    add("")
    add(f"unverified ({len(verdict['unverified'])}):")
    for item in verdict["unverified"]:
        add(f"  - {item['path']} ({item['change']})")
    add("")
    add(f"ignored fields ({len(verdict['ignored'])}):")
    for name in verdict["ignored"]:
        add(f"  - {name}")
    add("")
    add(f"unknown ({len(verdict['unknown'])}):")
    for name in verdict["unknown"]:
        add(f"  - {name}")
    add("")
    code = int(verdict["exit_code"])
    add(f"exit: {code} {EXIT_NAMES.get(code, 'UNKNOWN')}")
    add("")
    add(DISCLAIMER)
    return ("\n".join(lines) + "\n").encode("utf-8", "replace"), code


def render_error(message: bytes) -> bytes:
    return message
