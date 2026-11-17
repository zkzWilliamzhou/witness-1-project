"""Classification: the four buckets, never a single green verdict.

Pure module. `classify` compares a locked Receipt with a freshly built one.
"""

from __future__ import annotations

from typing import Any

from . import TOOL_VERSION
from .canonical import NORMALIZERS_VERSION
from .errors import EXIT_DRIFT, EXIT_INCONCLUSIVE, EXIT_UNVERIFIED, pick_exit
from .tree import TreeSnapshot, diff


def _entry_core(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in ("prev", "hash")}


def _compare_entries(
    locked: dict[str, Any], current: dict[str, Any]
) -> tuple[str, list[str]]:
    """Return (status, changed_field_names)."""
    if locked.get("status") != "ok" or current.get("status") != "ok":
        return "inconclusive", ["status"]
    policy = locked.get("policy", {})
    changed: list[str] = []
    for field in ("stdout", "stderr"):
        if policy.get(field) == "ignore":
            continue
        if locked.get(field, {}).get("sha") != current.get(field, {}).get("sha"):
            changed.append(field)
    if policy.get("exit") != "ignore" and locked.get("exit_code") != current.get("exit_code"):
        changed.append("exit")
    if locked.get("files") != current.get("files"):
        changed.append("files")
    if changed:
        return "drift", changed
    return "unchanged", []


def _inconclusive_reasons(
    locked: dict[str, Any], current: dict[str, Any], manifest_sha: str, fingerprint: str
) -> list[str]:
    reasons: list[str] = []
    if locked.get("env_fingerprint") != current.get("env_fingerprint"):
        reasons.append("environment fingerprint changed")
    if locked.get("tool_version") != current.get("tool_version"):
        reasons.append("tool version changed")
    if locked.get("manifest_sha") != current.get("manifest_sha") or locked.get("manifest_sha") != manifest_sha:
        reasons.append("manifest changed")
    if locked.get("normalizers_version") != NORMALIZERS_VERSION:
        reasons.append("normaliser version changed")
    return reasons


def classify(
    locked: dict[str, Any],
    current: dict[str, Any],
    current_tree: TreeSnapshot,
    locked_tree: TreeSnapshot,
    manifest_sha: str,
    fingerprint: str,
    all_touches: set[str],
    *,
    with_tree: bool = True,
) -> dict[str, Any]:
    locked_by_id = {e["id"]: e for e in locked.get("entries", [])}
    current_by_id = {e["id"]: e for e in current.get("entries", [])}

    unchanged: list[str] = []
    drift: list[dict[str, Any]] = []
    inconclusive: list[dict[str, str]] = []
    ignored: list[str] = []
    unknown: list[str] = []

    for reason in _inconclusive_reasons(locked, current, manifest_sha, fingerprint):
        inconclusive.append({"kind": "environment", "detail": reason})

    for eid in sorted(set(locked_by_id) | set(current_by_id)):
        old = locked_by_id.get(eid)
        new = current_by_id.get(eid)
        if old is None or new is None:
            inconclusive.append({"kind": "entry", "detail": f"{eid}: entry set differs"})
            continue
        status, fields = _compare_entries(old, new)
        ignored.extend(f"{eid}.{name}" for name in old.get("ignored_fields", []))
        if status == "unchanged":
            unchanged.append(eid)
        elif status == "drift":
            drift.append(
                {
                    "id": eid,
                    "argv": list(old.get("argv", [])),
                    "fields": fields,
                    "before_sha": old.get("hash", ""),
                    "after_sha": new.get("hash", ""),
                }
            )
        else:
            inconclusive.append(
                {"kind": "entry", "detail": f"{eid}: {old.get('reason') or new.get('reason') or 'not executable'}"}
            )

    unverified: list[dict[str, str]] = []
    if with_tree:
        for change in diff(locked_tree, current_tree):
            path = change["path"]
            if path not in all_touches:
                unverified.append({"path": path, "change": change["change"]})
            elif change["change"] == "deleted":
                inconclusive.append({"kind": "touches", "detail": f"{path}: declared touched file is missing"})
        for path in sorted(all_touches):
            if path not in current_tree.files:
                inconclusive.append({"kind": "touches", "detail": f"{path}: declared touched file is missing"})
    else:
        unknown.append("tree comparison not performed for receipt-to-receipt diff")

    candidates = []
    if drift:
        candidates.append(EXIT_DRIFT)
    if inconclusive:
        candidates.append(EXIT_INCONCLUSIVE)
    if unverified:
        candidates.append(EXIT_UNVERIFIED)
    exit_code = pick_exit(candidates)

    return {
        "version": 1,
        "tool_version": TOOL_VERSION,
        "normalizers_version": NORMALIZERS_VERSION,
        "manifest_sha": manifest_sha,
        "env_fingerprint_locked": locked.get("env_fingerprint", ""),
        "env_fingerprint_current": current.get("env_fingerprint", ""),
        "tree_root_locked": locked.get("tree_root", ""),
        "tree_root_current": current.get("tree_root", ""),
        "observed": drift,
        "unchanged": sorted(unchanged),
        "ignored": sorted(set(ignored)),
        "inconclusive": inconclusive,
        "unverified": unverified,
        "unknown": unknown,
        "exit_code": exit_code,
    }


def diff_receipts(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Compare two receipts without executing anything and without tree data."""
    fake_tree = TreeSnapshot()
    return classify(
        left,
        right,
        fake_tree,
        fake_tree,
        left.get("manifest_sha", ""),
        left.get("env_fingerprint", ""),
        set(),
        with_tree=False,
    )
