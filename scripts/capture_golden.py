#!/usr/bin/env python3
"""Capture the behaviour-preservation oracle.

Writes a deterministic, byte-level golden corpus of CLI invocations. Run once
BEFORE the architecture refactor (--out golden-pre.json) and once AFTER
(--out golden-post.json). The controller compares the two files; any byte
difference reverts the refactor.

Determinism: the fixture lives at a FIXED path, no timestamps/PIDs/paths are
stored in receipts, and every case starts from a freshly rebuilt tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
GOLDEN = PROJECT / ".golden"
REPO = GOLDEN / "repo"
ENV = dict(os.environ)
ENV["PYTHONPATH"] = str(PROJECT)
PY = sys.executable

README = "# golden\n\n```bash witness\npython echo.py\n```\n"
ECHO = "from helper import payload\nprint(payload())\n"
HELPER = "def payload():\n    return 'hello witness'\n# stable\n"
NOTE = "an untouched file\n"


def cli(*args: str) -> dict:
    proc = subprocess.run(
        [PY, "-m", "witnesspkg", *args],
        cwd=str(PROJECT), env=ENV,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
    )
    return {
        "argv": list(args),
        "exit": proc.returncode,
        "stdout_hex": proc.stdout.hex(),
        "stderr_hex": proc.stderr.hex(),
        "stdout_len": len(proc.stdout),
        "stderr_len": len(proc.stderr),
    }


def state(name: str) -> str:
    return str(REPO / ".witness" / name)


def state_digests() -> dict:
    result = {}
    folder = REPO / ".witness"
    if not folder.is_dir():
        return result
    for path in sorted(folder.iterdir()):
        if path.is_file():
            data = path.read_bytes()
            result[path.name] = {"sha": hashlib.sha256(data).hexdigest(), "size": len(data)}
    return result


def reset_repo(mutate=None) -> None:
    shutil.rmtree(REPO, ignore_errors=True)
    REPO.mkdir(parents=True, exist_ok=True)
    (REPO / "README.md").write_text(README, encoding="utf-8")
    (REPO / "echo.py").write_text(ECHO, encoding="utf-8")
    (REPO / "helper.py").write_text(HELPER, encoding="utf-8")
    (REPO / "note.txt").write_text(NOTE, encoding="utf-8")
    if mutate:
        mutate()


def write_json(path: Path, obj: dict) -> None:
    path.write_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n")


def m_benign(root=None):
    (REPO / "helper.py").write_text(
        "def payload():\n    return 'hello witness'\n# benign comment\n", encoding="utf-8"
    )


def m_benign_plus_file(root=None):
    m_benign()
    (REPO / "surprise.txt").write_text("agent added this\n", encoding="utf-8")


def m_drift(root=None):
    (REPO / "helper.py").write_text("def payload():\n    return 'HELLO witness'\n", encoding="utf-8")


def m_drift_plus_file(root=None):
    m_drift()
    (REPO / "surprise.txt").write_text("agent added this\n", encoding="utf-8")


STATES = [
    ("A-baseline", None),
    ("B-benign", m_benign),
    ("C-unverified", m_benign_plus_file),
    ("D-drift", m_drift),
    ("E-drift-unverified", m_drift_plus_file),
]

COMMANDS = [
    ("check", ["--root", str(REPO), "check"]),
    ("check-json", ["--root", str(REPO), "check", "--json"]),
    ("report", ["--root", str(REPO), "report"]),
    ("report-json", ["--root", str(REPO), "report", "--json"]),
    ("verify", ["--root", str(REPO), "verify"]),
    ("version", ["--root", str(REPO), "version"]),
    ("diff", ["diff", str(GOLDEN / "left.json"), str(GOLDEN / "right.json")]),
    ("diff-json", ["diff", str(GOLDEN / "left.json"), str(GOLDEN / "right.json"), "--json"]),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    shutil.rmtree(GOLDEN, ignore_errors=True)
    GOLDEN.mkdir(parents=True, exist_ok=True)
    cases: list[dict] = []
    started = time.perf_counter()

    for label, mutate in STATES:
        # Always lock the pristine baseline, THEN let the "agent" mutate.
        reset_repo()
        init = cli("--root", str(REPO), "init")
        cases.append({"name": f"{label}/00-init", **init, "state": state_digests()})
        lock = cli("--root", str(REPO), "lock")
        cases.append({"name": f"{label}/01-lock", **lock, "state": state_digests()})
        shutil.copy2(state("receipt.json"), GOLDEN / "left.json")
        shutil.copy2(state("receipt.json"), GOLDEN / "right.json")
        if mutate:
            mutate()
        for command_label, argv in COMMANDS:
            result = cli(*argv)
            cases.append({"name": f"{label}/{command_label}", **result, "state": state_digests()})

    # Extra error-path cases.
    reset_repo()
    cli("--root", str(REPO), "init")
    cli("--root", str(REPO), "lock")
    cases.append({"name": "Z/bad-root", **cli("--root", str(GOLDEN / "missing"), "check"), "state": state_digests()})
    receipt = json.loads(Path(state("receipt.json")).read_text(encoding="utf-8"))
    receipt["entries"][0]["stdout"]["text"] = "forged"
    write_json(Path(state("receipt.json")), receipt)
    cases.append({"name": "Z/tampered-verify", **cli("--root", str(REPO), "verify"), "state": state_digests()})
    Path(state("receipt.json")).write_bytes(b"{not json")
    cases.append({"name": "Z/malformed-check", **cli("--root", str(REPO), "check"), "state": state_digests()})
    cases.append({"name": "Z/diff-missing", **cli("diff", str(GOLDEN / "nope.json"), str(GOLDEN / "nope2.json")), "state": state_digests()})
    cases.append({"name": "Z/no-command", **cli(), "state": state_digests()})
    cases.append({"name": "Z/version", **cli("version"), "state": state_digests()})

    elapsed = time.perf_counter() - started
    bundle = {
        "version": 1,
        "tool": "witness",
        "python": sys.version.split()[0],
        "fixture": str(REPO),
        "case_count": len(cases),
        "elapsed_seconds_recorded": False,  # elapsed is intentionally NOT stored
        "cases": cases,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json.dumps(bundle, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    print(f"captured {len(cases)} cases in {elapsed:.2f}s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
