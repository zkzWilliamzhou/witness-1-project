#!/usr/bin/env python3
"""Produce a real RED -> GREEN transcript for the TDD gate.

The real receipt.py is temporarily broken in place (chain_problems always
returns []), with a backup and a try/finally restore. Two tamper-detection
tests must then FAIL with assertion failures. After restore they must PASS.
Output goes to docs/evidence/red-green.log.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
BACKUP = PROJECT / ".redcopy" / "receipt.py.orig"
LOG = PROJECT / "docs" / "evidence" / "red-green.log"
TARGET = PROJECT / "witnesspkg" / "receipt.py"
TESTS = [
    "test_core.TestSandboxAndReceipt.test_T_S6_4_T_S6_5_chain_and_tamper",
    "test_cli.TestEndToEnd.test_T_S6_5_verify_detects_tamper",
]
PYPATH = os.pathsep.join([str(PROJECT), str(PROJECT / "tests")])


def run(label: str) -> tuple[int, str]:
    env = {**os.environ, "PYTHONPATH": PYPATH}
    lines = [f"--- {label} ---", f"PYTHONPATH={PYPATH}"]
    combined = subprocess.run(
        [sys.executable, "-m", "unittest", *TESTS, "-v"],
        cwd=str(PROJECT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
    )
    body = (combined.stdout + combined.stderr).decode("utf-8", "replace")
    lines.append("$ python -m unittest " + " ".join(TESTS) + " -v")
    lines.append(body.rstrip())
    lines.append(f"combined_exit={combined.returncode}")
    return combined.returncode, "\n".join(lines) + "\n"


def main() -> int:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    BACKUP.parent.mkdir(parents=True, exist_ok=True)
    original = TARGET.read_bytes()
    BACKUP.write_bytes(original)
    needle = b"def chain_problems(receipt: dict[str, Any]) -> list[str]:\n"
    assert needle in original, "could not locate chain_problems"
    broken = original.replace(
        needle,
        needle + b"    return []  # DELIBERATE RED: tamper detection disabled\n",
        1,
    )
    try:
        TARGET.write_bytes(broken)
        red_code, red_text = run("RED (chain_problems deliberately disabled in receipt.py)")
    finally:
        TARGET.write_bytes(original)

    green_code, green_text = run("GREEN (receipt.py restored)")
    shutil.rmtree(BACKUP.parent, ignore_errors=True)

    red_valid = red_code != 0 and "AssertionError" in red_text and "ModuleNotFoundError" not in red_text
    green_valid = green_code == 0 and "\nOK" in green_text
    header = [
        "RED-GREEN TRANSCRIPT — witness",
        "Gate: tests must FAIL before the fix and PASS after it, with real assertion failures.",
        f"RED combined exit={red_code} (non-zero + AssertionError required): {'OK' if red_valid else 'FAILED'}",
        f"GREEN combined exit={green_code} (zero required): {'OK' if green_valid else 'FAILED'}",
        "",
    ]
    LOG.write_text("\n".join(header) + red_text + "\n" + green_text, encoding="utf-8")
    print(f"red_valid={red_valid} green_valid={green_valid} -> {LOG}")
    return 0 if (red_valid and green_valid) else 1


if __name__ == "__main__":
    raise SystemExit(main())
