"""Redaction, versioned normalisers, and deterministic hashing.

Invariant: redaction runs BEFORE normalisation and BEFORE hashing. The same
canonical_bytes() is used before and after the architecture refactor.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

ZERO_HASH = "0" * 64
NORMALIZERS_VERSION = "n1"

# Fixed order. Never reorder without bumping NORMALIZERS_VERSION.
NORMALIZER_NAMES = (
    "line_endings",
    "ansi",
    "paths",
    "timestamps",
    "hex_addresses",
    "uuids",
)


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj,
        sort_keys=True,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_text(obj: Any) -> str:
    return canonical_bytes(obj).decode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8", "surrogateescape"))


def sha256_obj(obj: Any) -> str:
    return sha256_bytes(canonical_bytes(obj))


_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")
_ISO_TS = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
)
_EPOCH = re.compile(r"\b1[5-9]\d{8}(?:\.\d+)?\b")
_HEXADDR = re.compile(r"\b0x[0-9a-fA-F]{6,16}\b")
_UUID = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_TOKEN = re.compile(r"[A-Za-z0-9+/=_.-]{20,}")
_HEX_ONLY = re.compile(r"[0-9a-fA-F]+")

_SECRET_PATTERNS = (
    ("sk", re.compile(r"\bsk-[A-Za-z0-9_-]{12,}")),
    ("ghp", re.compile(r"\bghp_[A-Za-z0-9]{12,}")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{12,}")),
    ("akia", re.compile(r"\bAKIA[0-9A-Z]{12,}")),
    ("bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{8,}")),
    ("slack", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{8,}")),
)

_REDACT_PLACEHOLDER = "$REDACTED"


def _looks_high_entropy(value: str) -> bool:
    if len(value) < 20:
        return False
    if not any(c.isdigit() for c in value) or not any(c.isalpha() for c in value):
        return False
    # A bare hex digest is a hash, not a credential. Redacting it would hide
    # real drift in commands that legitimately print digests.
    if _HEX_ONLY.fullmatch(value):
        return False
    distinct = len(set(value))
    if distinct < 8:
        return False
    counts: dict[str, int] = {}
    for c in value:
        counts[c] = counts.get(c, 0) + 1
    entropy = -sum((n / len(value)) * math.log2(n / len(value)) for n in counts.values())
    return entropy >= 3.0


def redact(text: str, env_values: dict[str, str]) -> tuple[str, list[str]]:
    """Replace known secret shapes and allowlisted env values.

    Returns (redacted_text, sorted list of rule names that fired). Never
    returns the secret itself anywhere.
    """
    fired: set[str] = set()

    # Longest first so a short value cannot mask a longer one.
    for name, value in sorted(env_values.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if value and len(value) >= 4 and value in text:
            text = text.replace(value, f"$ENV:{name}")
            fired.add("env")

    for name, pattern in _SECRET_PATTERNS:
        text, count = pattern.subn(_REDACT_PLACEHOLDER, text)
        if count:
            fired.add(name)

    def _token_sub(match: re.Match[str]) -> str:
        if _looks_high_entropy(match.group(0)):
            fired.add("entropy")
            return _REDACT_PLACEHOLDER
        return match.group(0)

    text = _TOKEN.sub(_token_sub, text)
    return text, sorted(fired)


def apply_normalizers(
    text: str,
    names: list[str] | tuple[str, ...],
    path_replacements: dict[str, str] | None = None,
) -> str:
    """Apply a subset of the versioned normalisers in the fixed global order."""
    selected = set(names)
    replacements = path_replacements or {}

    if "line_endings" in selected:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if "ansi" in selected:
        text = _ANSI.sub("", text)
    if "paths" in selected:
        # Longest first, so a nested temp path is not partially replaced.
        for raw in sorted(replacements, key=len, reverse=True):
            text = text.replace(raw, replacements[raw])
    if "timestamps" in selected:
        text = _ISO_TS.sub("$TIMESTAMP", text)
        text = _EPOCH.sub("$TIMESTAMP", text)
    if "hex_addresses" in selected:
        text = _HEXADDR.sub("$HEXADDR", text)
    if "uuids" in selected:
        text = _UUID.sub("$UUID", text)
    return text


def normalize_output(
    text: str,
    env_values: dict[str, str],
    names: list[str] | tuple[str, ...],
    path_replacements: dict[str, str] | None = None,
) -> tuple[str, list[str], list[str]]:
    """Redact, then normalise. Returns (text, redaction_rules, normaliser_names)."""
    redacted, rules = redact(text, env_values)
    ordered = [n for n in NORMALIZER_NAMES if n in set(names)]
    final = apply_normalizers(redacted, ordered, path_replacements)
    return final, rules, ordered
