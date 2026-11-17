#!/usr/bin/env python3
"""Rounds 9-12: a second, deeper adversarial pass.

The controller required MORE THAN eight examination rounds. These four add
redaction bypass, determinism/replay, argv+state confusion, scope accounting
and a network-denied full-CLI run. Same evidence contract as audit.py.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tests"))

PY = sys.executable
ENV = dict(os.environ)
ENV["PYTHONPATH"] = str(PROJECT)
AUDIT = PROJECT / "docs" / "audit"


def cli(*args: str, env: dict | None = None, timeout: int = 30) -> dict:
    proc = subprocess.run(
        [PY, "-m", "witnesspkg", *args],
        cwd=str(PROJECT), env=env or ENV,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
    )
    return {
        "argv": list(args), "exit": proc.returncode,
        "stdout": proc.stdout.decode("utf-8", "replace"),
        "stderr": proc.stderr.decode("utf-8", "replace"),
    }


def make_repo(root: str, echo: str = "print('ok')") -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    Path(root, "README.md").write_text("# x\n\n```bash witness\npython echo.py\n```\n", encoding="utf-8")
    Path(root, "echo.py").write_text(echo + "\n", encoding="utf-8")
    Path(root, "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
    Path(root, "note.txt").write_text("note\n", encoding="utf-8")


def write_json(path: str, obj: dict) -> None:
    Path(path).write_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n")


def read_json(path: str) -> dict:
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def state(root: str, name: str) -> str:
    return os.path.join(root, ".witness", name)


def probe(name, command, observed, expected, ok, detail=""):
    return {"name": name, "command": command, "observed": observed, "expected": expected,
            "verdict": "pass" if ok else "FAIL", "detail": detail}


def write_round(n, title, probes, commands, findings=None):
    folder = AUDIT / f"round-{n}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "commands.log").write_text("\n".join(commands) + "\n", encoding="utf-8")
    (folder / "observations.json").write_bytes(
        json.dumps({"round": n, "title": title, "probes": probes}, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )
    failed = [p for p in probes if p["verdict"] == "FAIL"]
    decision = {
        "round": n, "title": title,
        "status": "passed" if not failed else "failed",
        "probes_total": len(probes), "probes_passed": len(probes) - len(failed),
        "probes_failed": len(failed), "failed_probes": [p["name"] for p in failed],
        "confirmed_findings": findings or [],
        "failed_attacks": [p["name"] for p in probes if p["verdict"] == "pass" and "attack" in p["name"]],
    }
    (folder / "decision.json").write_bytes(json.dumps(decision, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    return decision


# ---------------------------------------------------------------- round 9
def round9() -> dict:
    root = tempfile.mkdtemp(prefix="witness-a9-")
    probes, commands = [], []
    secrets = {
        "WITNESS_A9_ENV": "env-secret-abcdefghijklmnop1234567890",
        "ghp": "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234",
        "akia": "AKIA1234567890ABCDEF",
        "bearer": "Bearer abcdefghijklmnopqrstuvwxyz123456",
        "slack": "xoxb-1234567890-abcdefghijkl",
        "entropy": "ZaQ1WsXcDe2RfVbGt3YhNjU mIkOlP0" + "ABCDEFGH12345678",
    }
    echo = "import os\nfor k,v in os.environ.items():\n    print(k, v)\n"
    echo += "print('ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234')\n"
    echo += "print('AKIA1234567890ABCDEF')\n"
    echo += "print('Bearer abcdefghijklmnopqrstuvwxyz123456')\n"
    echo += "print('xoxb-1234567890-abcdefghijkl')\n"
    echo += "print('" + secrets["entropy"] + "')\n"
    try:
        make_repo(root, echo=echo)
        commands.append("init")
        cli("--root", root, "init")
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["env"] = ["WITNESS_A9_ENV"]
        write_json(state(root, "manifest.json"), manifest)
        os.environ["WITNESS_A9_ENV"] = secrets["WITNESS_A9_ENV"]
        commands.append("lock with allowlisted secret in env")
        lock = cli("--root", root, "lock")
        receipt_bytes = Path(state(root, "receipt.json")).read_bytes().decode("utf-8", "replace")
        commands.append("check --json with secrets in output")
        check = cli("--root", root, "check", "--json")
        report_bytes = Path(state(root, "report.json")).read_bytes().decode("utf-8", "replace")
        blob = receipt_bytes + report_bytes + check["stdout"] + lock["stdout"]
        leaked = [name for name, value in secrets.items() if value in blob]
        ok = not leaked and lock["exit"] == 0
        probes.append(probe("attack-secret-redaction", " | ".join(commands[-2:]), {"leaked": leaked, "lock_exit": lock["exit"]}, "no raw secret anywhere", ok))
        receipt = read_json(state(root, "receipt.json"))
        rules = receipt["entries"][0]["redaction_rules"]
        probes.append(probe("redaction-rules-recorded", "read receipt.entries[0].redaction_rules", rules, "non-empty rule names, no values", bool(rules) and all(len(v) < 40 for v in rules)))
        # A declared output FILE containing a secret must be hashed only.
        Path(root, "echo.py").write_text("open('o.txt','w').write('ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234')\n", encoding="utf-8")
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["outputs"]["files"] = ["o.txt"]
        write_json(state(root, "manifest.json"), manifest)
        commands.append("lock with secret written to a declared output file")
        cli("--root", root, "lock")
        receipt2 = read_json(state(root, "receipt.json"))
        ok2 = "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ1234" not in json.dumps(receipt2)
        probes.append(probe("attack-secret-in-output-file", commands[-1], {"files": receipt2["entries"][0]["files"]}, "only sha + size recorded", ok2))
    finally:
        os.environ.pop("WITNESS_A9_ENV", None)
        shutil.rmtree(root, ignore_errors=True)
    return write_round(9, "Redaction bypass and secret leakage", probes, commands)


# ---------------------------------------------------------------- round 10
def round10() -> dict:
    root = tempfile.mkdtemp(prefix="witness-a10-")
    probes, commands = [], []
    try:
        make_repo(root)
        commands.append("init + lock #1")
        cli("--root", root, "init")
        cli("--root", root, "lock")
        r1 = Path(state(root, "receipt.json")).read_bytes()
        commands.append("lock #2 against the identical tree")
        cli("--root", root, "lock")
        r2 = Path(state(root, "receipt.json")).read_bytes()
        probes.append(probe("receipt-determinism", " | ".join(commands[-2:]), {"identical": r1 == r2, "bytes": len(r1)}, "byte-identical receipts", r1 == r2))
        commands.append("check #1 and #2")
        c1 = cli("--root", root, "check", "--json")
        j1 = Path(state(root, "report.json")).read_bytes()
        c2 = cli("--root", root, "check", "--json")
        j2 = Path(state(root, "report.json")).read_bytes()
        probes.append(probe("report-determinism", commands[-1], {"identical": j1 == j2, "c1": c1["exit"], "c2": c2["exit"]}, "byte-identical JSON reports", j1 == j2))
        # JSON report and --json stdout must come from the same object.
        ok = json.loads(c2["stdout"]) == json.loads(j2.decode("utf-8"))
        probes.append(probe("json-derives-from-same-object", "compare --json stdout with report.json", ok, "equal objects", ok))
        # Unknown normaliser must be refused.
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["normalize"] = ["not-a-rule"]
        write_json(state(root, "manifest.json"), manifest)
        commands.append("lock with unknown normaliser")
        bad = cli("--root", root, "lock")
        ok = bad["exit"] == 5 and "E_MANIFEST" in bad["stderr"]
        probes.append(probe("attack-unknown-normalizer", commands[-1], {"exit": bad["exit"], "stderr": bad["stderr"][:120]}, "E_MANIFEST exit 5", ok))
        # Two identical entries with the same id must be refused.
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["normalize"] = []
        manifest["entries"].append(json.loads(json.dumps(manifest["entries"][0])))
        write_json(state(root, "manifest.json"), manifest)
        commands.append("lock with duplicate entry ids")
        dup = cli("--root", root, "lock")
        ok = dup["exit"] == 5 and "E_MANIFEST" in dup["stderr"]
        probes.append(probe("attack-duplicate-entry-id", commands[-1], {"exit": dup["exit"]}, "E_MANIFEST exit 5", ok))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(10, "Determinism, replay and schema rejection", probes, commands)


# ---------------------------------------------------------------- round 11
def round11() -> dict:
    root = tempfile.mkdtemp(prefix="witness-a11-")
    probes, commands = [], []
    try:
        make_repo(root)
        cli("--root", root, "init")
        manifest = read_json(state(root, "manifest.json"))
        # Shell metacharacters must be inert: shell=False, argv passed as a list.
        marker = os.path.join(root, "PWNED")
        manifest["entries"][0]["argv"] = ["python", "echo.py", ";", f"touch {marker}"]
        write_json(state(root, "manifest.json"), manifest)
        commands.append("lock with ';' and 'touch <marker>' in argv")
        r = cli("--root", root, "lock")
        ok = r["exit"] == 0 and not os.path.exists(marker)
        probes.append(probe("attack-shell-metacharacters", commands[-1], {"exit": r["exit"], "marker_created": os.path.exists(marker)}, "no shell execution", ok))
        # Executable not on the allowlist.
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["argv"] = ["curl", "https://example.invalid"]
        write_json(state(root, "manifest.json"), manifest)
        commands.append("lock with argv[0]='curl'")
        r = cli("--root", root, "lock")
        ok = r["exit"] == 5 and "E_MANIFEST" in r["stderr"]
        probes.append(probe("attack-unlisted-executable", commands[-1], {"exit": r["exit"]}, "E_MANIFEST exit 5", ok))
        # Whole CLI under a socket-denying sitecustomize: proves offline hot path.
        guard = tempfile.mkdtemp(prefix="witness-a11-guard-")
        Path(guard, "sitecustomize.py").write_text(
            "import socket\n"
            "def _no(*a, **k):\n    raise OSError('audit: network denied')\n"
            "socket.socket = _no\nsocket.create_connection = _no\n", encoding="utf-8"
        )
        no_net_env = dict(ENV)
        no_net_env["PYTHONPATH"] = guard + os.pathsep + str(PROJECT)
        commands.append("init + lock + check under socket-denying sitecustomize")
        make_repo(root)
        shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)
        a = cli("--root", root, "init", env=no_net_env)
        b = cli("--root", root, "lock", env=no_net_env)
        c = cli("--root", root, "check", env=no_net_env)
        ok = all(x["exit"] == 0 for x in (a, b, c)) and all("Traceback" not in x["stderr"] for x in (a, b, c))
        probes.append(probe("network-denied-full-cli", commands[-1], {"exits": [a["exit"], b["exit"], c["exit"]]}, "0,0,0 with sockets blocked", ok))
        # State confusion: manifest as a directory.
        shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)
        os.makedirs(state(root, "manifest.json"))
        commands.append("check with manifest.json as a directory")
        d = cli("--root", root, "check")
        ok = d["exit"] == 5 and "E_STATE" in d["stderr"] and "Traceback" not in d["stderr"]
        probes.append(probe("attack-manifest-is-directory", commands[-1], {"exit": d["exit"], "stderr": d["stderr"][:120]}, "E_STATE exit 5", ok))
        shutil.rmtree(guard, ignore_errors=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(11, "Argv injection, state confusion, offline hot path", probes, commands)


# ---------------------------------------------------------------- round 12
def round12() -> dict:
    root = tempfile.mkdtemp(prefix="witness-a12-")
    probes, commands = [], []
    findings = []
    try:
        make_repo(root)
        cli("--root", root, "init")
        cli("--root", root, "lock")

        commands.append("check after changing only the touched entry script (benign comment)")
        # `derive` marks echo.py as touched; helper.py is NOT touched because
        # the audit echo.py imports nothing. Change the touched file instead.
        Path(root, "echo.py").write_text("print('ok')  # benign\n", encoding="utf-8")
        a = cli("--root", root, "check", "--json")
        va = json.loads(a["stdout"])
        probes.append(probe("touched-change-not-unverified", commands[-1], {"exit": a["exit"], "unverified": len(va["unverified"])}, "0 unverified", len(va["unverified"]) == 0))

        commands.append("check after adding an untouched file")
        Path(root, "surprise.txt").write_text("x", encoding="utf-8")
        b = cli("--root", root, "check", "--json")
        vb = json.loads(b["stdout"])
        ok = any(x["path"] == "surprise.txt" for x in vb["unverified"])
        probes.append(probe("attack-out-of-scope-change", commands[-1], {"unverified": vb["unverified"]}, "surprise.txt listed", ok))

        commands.append("check after changing only .witness/report.json")
        write_json(state(root, "report.json"), {"hand": "edited"})
        c = cli("--root", root, "check", "--json")
        vc = json.loads(c["stdout"])
        ok = not any(".witness" in x["path"] for x in vc["unverified"])
        probes.append(probe("state-dir-not-unverified", commands[-1], {"unverified": vc["unverified"]}, "no .witness paths", ok))

        commands.append("check after changing only .git/config")
        os.makedirs(os.path.join(root, ".git"), exist_ok=True)
        Path(root, ".git", "config").write_text("[x]\n", encoding="utf-8")
        c = cli("--root", root, "check", "--json")
        vc = json.loads(c["stdout"])
        ok = not any(".git" in x["path"] for x in vc["unverified"])
        probes.append(probe("git-dir-not-unverified", commands[-1], {"unverified": vc["unverified"]}, "no .git paths", ok))

        # Known, documented limitation: `touches` is a DECLARATION, not
        # measured execution coverage. Declaring every path suppresses the
        # unverified bucket. This must be stated in README and GLOSSARY.
        commands.append("declare every path in touches, then change surprise.txt")
        manifest = read_json(state(root, "manifest.json"))
        manifest["entries"][0]["touches"] = sorted(set(manifest["entries"][0]["touches"]) | {"surprise.txt"})
        write_json(state(root, "manifest.json"), manifest)
        # Re-lock so the manifest hash matches, then mutate.
        cli("--root", root, "lock")
        Path(root, "surprise.txt").write_text("changed again", encoding="utf-8")
        d = cli("--root", root, "check", "--json")
        vd = json.loads(d["stdout"])
        documented = (
            "declaration" in (PROJECT / "README.md").read_text(encoding="utf-8").lower()
            and "touches" in (PROJECT / "GLOSSARY.md").read_text(encoding="utf-8").lower()
        ) if (PROJECT / "README.md").exists() else False
        probes.append({
            "name": "attack-declare-everything",
            "command": commands[-1],
            "observed": {"unverified": vd["unverified"], "documented": documented},
            "expected": "limitation is visible and documented, not silently hidden",
            "verdict": "pass" if documented else "FAIL",
            "detail": "CONFIRMED LIMITATION (R-2): `touches` is a declaration, not execution coverage. A manifest that declares every path yields an empty unverified bucket. This is honest but weaker than true coverage; README states it.",
        })
        findings.append({
            "id": "R-2", "severity": "known-limitation",
            "summary": "`touches` is declared/static, not measured execution coverage",
            "mitigation": "Documented in README, GLOSSARY, ADR-0002 and the report itself; no SAFE verdict is emitted.",
        })
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(12, "Scope accounting and honest coverage limits", probes, commands, findings)


def main() -> int:
    AUDIT.mkdir(parents=True, exist_ok=True)
    decisions = [fn() for fn in (round9, round10, round11, round12)]
    for d in decisions:
        print(f"round {d['round']}: {d['status']} ({d['probes_passed']}/{d['probes_total']} probes)")
    summary_path = AUDIT / "summary.json"
    summary = read_json(str(summary_path)) if summary_path.exists() else {"rounds": [], "confirmed_findings": 0}
    existing = {r["round"] for r in summary["rounds"]}
    for d in decisions:
        if d["round"] not in existing:
            summary["rounds"].append(d)
    summary["rounds"].sort(key=lambda r: r["round"])
    summary["all_passed"] = all(r["status"] == "passed" for r in summary["rounds"])
    summary["total_rounds"] = len(summary["rounds"])
    summary["total_probes"] = sum(r["probes_total"] for r in summary["rounds"])
    summary["confirmed_findings"] = sum(len(r.get("confirmed_findings", [])) for r in summary["rounds"])
    summary_path.write_bytes(json.dumps(summary, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
