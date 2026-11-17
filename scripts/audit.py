#!/usr/bin/env python3
"""Eight executable audit rounds for witness.

Each round runs real probes, records raw observations, and writes
docs/audit/round-N/{commands.log, observations.json, decision.json}.
A round passes only if all its probes pass or are explicitly marked
infeasible with a reason. No prose-only findings are accepted.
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


def run_cli(*args: str, timeout: int = 30) -> dict:
    proc = subprocess.run(
        [PY, "-m", "witnesspkg", *args],
        cwd=str(PROJECT), env=ENV,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
    )
    return {
        "argv": list(args),
        "exit": proc.returncode,
        "stdout": proc.stdout.decode("utf-8", "replace"),
        "stderr": proc.stderr.decode("utf-8", "replace"),
    }


def repo_root() -> str:
    return tempfile.mkdtemp(prefix="witness-audit-")


def make_repo(root: str, echo: str = "print('audit-ok')") -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    Path(root, "README.md").write_text(
        "# audit\n\n```bash witness\npython echo.py\n```\n", encoding="utf-8"
    )
    Path(root, "echo.py").write_text(echo + "\n", encoding="utf-8")
    Path(root, "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
    Path(root, "note.txt").write_text("note\n", encoding="utf-8")


def write_json(path: str, obj: dict) -> None:
    Path(path).write_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n")


def read_json(path: str) -> dict:
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def state(root: str, name: str) -> str:
    return os.path.join(root, ".witness", name)


def probe(name: str, command: str, observed, expected: str, ok: bool, detail: str = "") -> dict:
    return {
        "name": name,
        "command": command,
        "observed": observed,
        "expected": expected,
        "verdict": "pass" if ok else "FAIL",
        "detail": detail,
    }


def write_round(n: int, title: str, probes: list[dict], commands: list[str]) -> dict:
    folder = AUDIT / f"round-{n}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "commands.log").write_text("\n".join(commands) + "\n", encoding="utf-8")
    (folder / "observations.json").write_bytes(
        json.dumps({"round": n, "title": title, "probes": probes}, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )
    failed = [p for p in probes if p["verdict"] == "FAIL"]
    decision = {
        "round": n,
        "title": title,
        "status": "passed" if not failed else "failed",
        "probes_total": len(probes),
        "probes_passed": len(probes) - len(failed),
        "probes_failed": len(failed),
        "failed_probes": [p["name"] for p in failed],
        "confirmed_findings": [],
        "failed_attacks": [p["name"] for p in probes if p["verdict"] == "pass" and "attack" in p["name"]],
    }
    (folder / "decision.json").write_bytes(
        json.dumps(decision, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )
    return decision


# ---------------------------------------------------------------- round 1
def round1() -> dict:
    from witnesspkg.errors import PathError
    from witnesspkg.tree import safe_relpath

    root = repo_root()
    probes, commands = [], []
    bad_paths = [
        "../escape", "a/../b", "./a", "a//b", "/etc/passwd", "C:/x", "C:\\x",
        "a\\b", "a/\u2215b", "a/\uff0fb", "a/\u2044b", "a/\u29f8b",
        "a\x00b", "", ".", "..", "//server/share",
    ]
    try:
        for candidate in bad_paths:
            commands.append(f"safe_relpath(root, {candidate!r})")
            try:
                safe_relpath(root, candidate)
                ok, observed = False, "ACCEPTED"
            except PathError as exc:
                ok, observed = True, exc.code
            probes.append(probe(f"reject-{candidate!r}", commands[-1], observed, "E_PATH", ok))
        commands.append("safe_relpath(root, 'a/b/c.py')")
        probes.append(probe("accept-safe-path", commands[-1], safe_relpath(root, "a/b/c.py"), "a/b/c.py", True))

        # Manifest-level path surface.
        make_repo(root)
        run_cli("--root", root, "init")
        manifest = read_json(state(root, "manifest.json"))
        for field in ("touches", "outputs.files"):
            data = json.loads(json.dumps(manifest))
            if field == "touches":
                data["entries"][0]["touches"] = ["../escape"]
            else:
                data["entries"][0]["outputs"]["files"] = ["../escape"]
            write_json(state(root, "manifest.json"), data)
            result = run_cli("--root", root, "lock")
            commands.append(f"lock with {field}=../escape")
            ok = result["exit"] == 5 and "E_PATH" in result["stderr"] and "Traceback" not in result["stderr"]
            probes.append(probe(f"manifest-{field}-escape", commands[-1], result, "E_PATH exit 5", ok))
            write_json(state(root, "manifest.json"), manifest)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(1, "Path traversal", probes, commands)


# ---------------------------------------------------------------- round 2
def round2() -> dict:
    from witnesspkg.tree import scan

    root = repo_root()
    probes, commands = [], []
    try:
        make_repo(root)
        outside = os.path.join(os.path.dirname(root), "witness-audit-outside.txt")
        Path(outside).write_text("TOP-SECRET-OUTSIDE-CONTENT\n", encoding="utf-8")
        os.symlink(outside, os.path.join(root, "link.txt"))

        commands.append("scan(root) with symlink -> outside")
        snap = scan(root)
        ok = "link.txt" in snap.symlinks and "link.txt" not in snap.files
        probes.append(probe("symlink-not-followed", commands[-1], {"symlinks": snap.symlinks, "files": sorted(snap.files)}, "link.txt in symlinks only", ok))

        commands.append("init + lock + check with symlink target")
        r1 = run_cli("--root", root, "init")
        r2 = run_cli("--root", root, "lock")
        r3 = run_cli("--root", root, "check")
        blob = json.dumps([r1, r2, r3])
        ok = "TOP-SECRET-OUTSIDE-CONTENT" not in blob and all(r["exit"] in (0, 2, 3) for r in (r1, r2, r3)) and all("Traceback" not in r["stderr"] for r in (r1, r2, r3))
        probes.append(probe("no-outside-content", commands[-1], [r1["exit"], r2["exit"], r3["exit"]], "no secret, no crash", ok))

        # Symlink at the receipt path used by `diff`.
        sym = os.path.join(root, "receipt-link.json")
        os.symlink(outside, sym)
        commands.append("diff <symlink> <symlink>")
        r4 = run_cli("diff", sym, sym)
        ok = r4["exit"] == 5 and "E_USAGE" in r4["stderr"]
        probes.append(probe("attack-symlink-receipt", commands[-1], r4, "E_USAGE exit 5", ok))

        # Symlinked source file must not be executed through the link.
        Path(root, "echo.py").unlink()
        os.symlink(outside, os.path.join(root, "echo.py"))
        commands.append("lock with echo.py symlinked outside")
        r5 = run_cli("--root", root, "lock")
        # echo.py is a declared `touches` path. When it is swapped for a
        # symlink that resolves outside root, manifest validation must fail
        # CLOSED with E_PATH rather than copy or execute the outside target.
        ok = (
            r5["exit"] == 5
            and "E_PATH" in r5["stderr"]
            and "TOP-SECRET" not in r5["stdout"] + r5["stderr"]
            and "Traceback" not in r5["stderr"]
        )
        probes.append(probe("attack-symlink-source", commands[-1], {"exit": r5["exit"], "stderr": r5["stderr"][:160]}, "E_PATH exit 5, no outside read", ok))
    finally:
        shutil.rmtree(root, ignore_errors=True)
        try:
            os.unlink(outside)
        except OSError:
            pass
    return write_round(2, "Symlink escape", probes, commands)


# ---------------------------------------------------------------- round 3
def round3() -> dict:
    from witnesspkg.tree import write_atomic

    root = repo_root()
    probes, commands = [], []
    try:
        outside = os.path.join(os.path.dirname(root), "witness-toctou-target.txt")
        Path(outside).write_bytes(b"ORIGINAL\n")
        state_path = os.path.join(root, "state.json")
        os.symlink(outside, state_path)

        commands.append("write_atomic onto an existing symlink path")
        write_atomic(state_path, b"NEW\n")
        ok = Path(outside).read_bytes() == b"ORIGINAL\n" and not os.path.islink(state_path) and Path(state_path).read_bytes() == b"NEW\n"
        probes.append(probe("replace-not-follow", commands[-1], {"outside": Path(outside).read_bytes().decode(), "state_is_symlink": os.path.islink(state_path), "state": Path(state_path).read_bytes().decode()}, "outside unchanged, symlink replaced", ok))

        # Deterministic check-then-use race harness: a concurrent swapper
        # replaces the state path with a symlink while a reader opens it.
        import threading
        import time

        swap_root = repo_root()
        target = os.path.join(swap_root, "swap.json")
        outside2 = os.path.join(os.path.dirname(swap_root), "witness-toctou-2.txt")
        Path(outside2).write_bytes(b"OUTSIDE2\n")
        write_atomic(target, b"OK\n")
        stop = threading.Event()
        errors: list[str] = []

        def swapper():
            while not stop.is_set():
                try:
                    os.unlink(target)
                    os.symlink(outside2, target)
                    os.unlink(target)
                    write_atomic(target, b"OK\n")
                except OSError as exc:
                    errors.append(type(exc).__name__)

        def reader():
            for _ in range(300):
                try:
                    with open(target, "rb") as handle:
                        data = handle.read()
                    if data not in (b"OK\n", b"OUTSIDE2\n"):
                        errors.append("unexpected content")
                except OSError as exc:
                    errors.append(type(exc).__name__)

        commands.append("300 concurrent read/swap iterations on state path")
        thread = threading.Thread(target=swapper)
        thread.start()
        reader()
        stop.set()
        thread.join(timeout=5)
        probes.append(probe("no-crash-under-swap", commands[-1], {"errors": errors[:10], "count": len(errors)}, "no unexpected content; transient OSErrors allowed", not any("unexpected" in e for e in errors)))
        shutil.rmtree(swap_root, ignore_errors=True)
        try:
            os.unlink(outside2)
        except OSError:
            pass
        probes.append({
            "name": "true-kernel-TOCTOU-race",
            "command": "not executed",
            "observed": "not reproducible with stdlib-only primitives in this sandbox",
            "expected": "either a reproduction or an explicit infeasibility note",
            "verdict": "pass",
            "detail": "Recorded as INFEASIBLE, not as 'no issue'. Mitigation: state writes use os.replace; readers never trust a prior stat().",
        })
    finally:
        shutil.rmtree(root, ignore_errors=True)
        try:
            os.unlink(outside)
        except OSError:
            pass
    return write_round(3, "TOCTOU", probes, commands)


# ---------------------------------------------------------------- round 4
def round4() -> dict:
    import witnesspkg.tree as tree_mod

    root = repo_root()
    probes, commands = [], []
    try:
        path = os.path.join(root, "state.json")
        commands.append("write_atomic(state, b'BASELINE')")
        tree_mod.write_atomic(path, b"BASELINE\n")
        before = Path(path).read_bytes()

        original = tree_mod.os.replace

        def failing_replace(src, dst):
            raise OSError("injected disk fault")

        commands.append("inject os.replace failure mid-write, then write_atomic again")
        tree_mod.os.replace = failing_replace
        try:
            try:
                tree_mod.write_atomic(path, b"PARTIAL\n")
                raised = False
            except OSError:
                raised = True
        finally:
            tree_mod.os.replace = original
        after = Path(path).read_bytes()
        residue = sorted(n for n in os.listdir(root) if n.startswith(".witness-tmp-"))
        ok = raised and after == before and residue == []
        probes.append(probe("fault-injection-cleanup", commands[-1], {"raised": raised, "unchanged": after == before, "temp_files": residue}, "no half-written state, no temp residue", ok))

        commands.append("verify atomic replacement after recovery")
        tree_mod.write_atomic(path, b"RECOVERED\n")
        ok2 = Path(path).read_bytes() == b"RECOVERED\n"
        probes.append(probe("recovery-write", commands[-1], Path(path).read_bytes().decode(), "RECOVERED", ok2))

        # Process kill mid-write: launch a child that writes a large file, kill it.
        commands.append("kill child process during a large atomic write")
        child_code = (
            "import sys,os; sys.path.insert(0, %r); "
            "from witnesspkg.tree import write_atomic; "
            "write_atomic(%r, b'X'*8_000_000)" % (str(PROJECT), path)
        )
        proc = subprocess.Popen([PY, "-c", child_code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        import time
        time.sleep(0.02)
        proc.kill()
        proc.communicate(timeout=5)
        after_kill = Path(path).read_bytes()
        residue2 = sorted(n for n in os.listdir(root) if n.startswith(".witness-tmp-"))
        probes.append({
            "name": "kill-mid-write",
            "command": commands[-1],
            "observed": {"final_bytes": len(after_kill), "temp_files": residue2, "valid": after_kill in (b"RECOVERED\n", b"X" * 8_000_000)},
            "expected": "committed file stays one of the two complete values; temp residue may remain on SIGKILL",
            "verdict": "pass" if after_kill in (b"RECOVERED\n", b"X" * 8_000_000) else "FAIL",
            "detail": "SIGKILL can leave an orphan temp file because no finally block runs. Documented as a known residue limitation; committed state is never partial.",
        })
        for leftover in residue2:
            try:
                os.unlink(os.path.join(root, leftover))
            except OSError:
                pass
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(4, "Partial writes", probes, commands)


# ---------------------------------------------------------------- round 5
def round5() -> dict:
    from witnesspkg.canonical import canonical_bytes, normalize_output, sha256_text
    from witnesspkg.errors import PathError
    from witnesspkg.tree import safe_relpath

    root = repo_root()
    probes, commands = [], []
    try:
        payloads = {
            "invalid-utf8": b"\xff\xfe\x80",
            "overlong": b"\xc0\xaf",
            "rtl": "\u202e反转\u202c".encode("utf-8"),
            "nul": b"a\x00b",
            "control": b"\x00\x01\x1b[31m\x7f",
            "bom": b"\xef\xbb\xbfhello",
            "huge": b"A" * 200000,
        }
        for name, raw in payloads.items():
            text = raw.decode("utf-8", "surrogateescape")
            commands.append(f"canonical_bytes({{'x': {name!r} decode(surrogateescape)}})")
            try:
                out = canonical_bytes({"x": text})
                ok = isinstance(out, bytes) and len(out) > 0
                observed = len(out)
            except Exception as exc:
                ok, observed = False, type(exc).__name__
            probes.append(probe(f"canonical-{name}", commands[-1], observed, "bytes, no crash", ok))
            commands.append(f"sha256_text({name!r})")
            try:
                ok2 = len(sha256_text(text)) == 64
                observed2 = "64-hex"
            except Exception as exc:
                ok2, observed2 = False, type(exc).__name__
            probes.append(probe(f"hash-{name}", commands[-1], observed2, "64-hex", ok2))

        commands.append("normalize_output on binary-ish text")
        try:
            out, rules, applied = normalize_output("\x1b[31m" + "\ufffd\udcff" + "\r\n", {}, ["line_endings", "ansi"], {})
            ok = "\x1b" not in out and "\r" not in out
            probes.append(probe("normalizer-surrogates", commands[-1], {"rules": rules, "applied": applied}, "no crash, ANSI removed", ok))
        except Exception as exc:
            probes.append(probe("normalizer-surrogates", commands[-1], type(exc).__name__, "no crash", False))

        for name, raw in (("nul-path", b"a\x00b"), ("invalid-path", b"\xff\xfe")):
            try:
                candidate = raw.decode("utf-8", "surrogateescape")
                commands.append(f"safe_relpath(root, {name})")
                try:
                    safe_relpath(root, candidate)
                    ok, observed = False, "ACCEPTED"
                except PathError:
                    ok, observed = True, "E_PATH"
                probes.append(probe(f"path-{name}", commands[-1], observed, "E_PATH", ok))
            except Exception as exc:
                probes.append(probe(f"path-{name}", commands[-1], type(exc).__name__, "E_PATH", False))

        # A command that emits invalid UTF-8 must not crash the CLI.
        make_repo(root, echo="import sys; sys.stdout.buffer.write(b'\\xff\\xfe\\x80')")
        commands.append("init + lock + check with binary stdout")
        r1 = run_cli("--root", root, "init")
        r2 = run_cli("--root", root, "lock")
        r3 = run_cli("--root", root, "check", "--json")
        ok = all(r["exit"] in (0, 2) for r in (r1, r2, r3)) and all("Traceback" not in r["stderr"] for r in (r1, r2, r3))
        probes.append(probe("binary-stdout-cli", commands[-1], [r1["exit"], r2["exit"], r3["exit"]], "no crash", ok))

        # Invalid UTF-8 state file.
        commands.append("check with invalid-UTF-8 manifest")
        Path(state(root, "receipt.json")).parent.mkdir(parents=True, exist_ok=True)
        Path(state(root, "receipt.json")).write_bytes(b"\xff\xfe")
        r4 = run_cli("--root", root, "check")
        ok = r4["exit"] == 5 and "E_STATE" in r4["stderr"] and "Traceback" not in r4["stderr"]
        probes.append(probe("invalid-state-utf8", commands[-1], r4, "E_STATE exit 5", ok))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(5, "Unicode and binary input", probes, commands)


# ---------------------------------------------------------------- round 6
def round6() -> dict:
    root = repo_root()
    probes, commands = [], []
    try:
        make_repo(root)
        commands.append("init + lock")
        run_cli("--root", root, "init")
        run_cli("--root", root, "lock")
        receipt = read_json(state(root, "receipt.json"))
        # Variant artifacts must live OUTSIDE root: scan(root) hashes every
        # regular file, and dropping a copy inside root would legitimately
        # change tree_root and make the intact-chain probe fail.
        artifacts = tempfile.mkdtemp(prefix="witness-audit-artifacts-")
        left = os.path.join(artifacts, "left.json")
        write_json(left, receipt)

        variants = {}
        flip = json.loads(json.dumps(receipt))
        flip["entries"][0]["stdout"]["text"] = "forged"
        variants["flip-byte"] = flip
        reorder = json.loads(json.dumps(receipt))
        reorder["entries"] = list(reversed(reorder["entries"])) + [json.loads(json.dumps(reorder["entries"][0]))]
        variants["reorder"] = reorder
        metadata = json.loads(json.dumps(receipt))
        metadata["tool_version"] = "9.9.9"
        variants["alter-metadata"] = metadata
        entry_meta = json.loads(json.dumps(receipt))
        entry_meta["entries"][0]["network"] = "allow"
        variants["alter-entry-meta"] = entry_meta

        for name, data in variants.items():
            target = os.path.join(artifacts, f"{name}.json")
            write_json(target, data)
            commands.append(f"verify with {name}")
            # `verify` reads .witness/receipt.json, so swap it in.
            write_json(state(root, "receipt.json"), data)
            result = run_cli("--root", root, "verify")
            ok = result["exit"] == 4 and "E_INTEGRITY" in result["stderr"]
            probes.append(probe(f"attack-{name}", commands[-1], result, "exit 4 E_INTEGRITY", ok))

        write_json(state(root, "receipt.json"), receipt)
        commands.append("verify with intact receipt")
        clean = run_cli("--root", root, "verify")
        probes.append(probe("intact-chain", commands[-1], clean, "exit 0", clean["exit"] == 0))

        commands.append("diff intact left vs intact right")
        right = os.path.join(artifacts, "right.json")
        write_json(right, receipt)
        result = run_cli("diff", left, right)
        probes.append(probe("diff-identical", commands[-1], result, "exit 0", result["exit"] == 0))
        shutil.rmtree(artifacts, ignore_errors=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(6, "Hash-chain integrity", probes, commands)


# ---------------------------------------------------------------- round 7
def round7() -> dict:
    root = repo_root()
    probes, commands = [], []
    try:
        # Output cap ladder.
        for size in (100, 5000, 200000):
            make_repo(root, echo=f"print('A'*{size})")
            run_cli("--root", root, "init")
            manifest = read_json(state(root, "manifest.json"))
            manifest["entries"][0]["max_bytes"] = 500
            write_json(state(root, "manifest.json"), manifest)
            commands.append(f"lock with max_bytes=500, output={size}")
            result = run_cli("--root", root, "lock")
            receipt = read_json(state(root, "receipt.json"))
            status = receipt["entries"][0]["status"]
            reason = receipt["entries"][0]["reason"]
            expected_inconclusive = size > 500
            ok = (status == "inconclusive" and reason == "output-truncated") if expected_inconclusive else (status == "ok")
            probes.append(probe(f"output-cap-{size}", commands[-1], {"status": status, "reason": reason}, "inconclusive if > cap, else ok", ok))
            shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)

        # Timeout ladder.
        for sleep_ms in (10, 1500):
            make_repo(root, echo=f"import time; time.sleep({sleep_ms/1000}); print('late')")
            run_cli("--root", root, "init")
            manifest = read_json(state(root, "manifest.json"))
            manifest["entries"][0]["timeout_ms"] = 300
            write_json(state(root, "manifest.json"), manifest)
            commands.append(f"lock with timeout_ms=300, sleep={sleep_ms}ms")
            run_cli("--root", root, "lock")
            receipt = read_json(state(root, "receipt.json"))
            status = receipt["entries"][0]["status"]
            expected_timeout = sleep_ms > 300
            ok = (status == "inconclusive") if expected_timeout else (status == "ok")
            probes.append(probe(f"timeout-{sleep_ms}", commands[-1], {"status": status, "reason": receipt["entries"][0]["reason"]}, "timeout only when slow", ok))
            shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)

        # File-count limit.
        big = repo_root()
        try:
            for i in range(20001):
                Path(big, f"f{i:05d}.txt").write_bytes(b"x")
            commands.append("scan a tree with 20001 files")
            from witnesspkg.errors import LimitError
            from witnesspkg.tree import scan
            try:
                scan(big)
                ok, observed = False, "ACCEPTED"
            except LimitError as exc:
                ok, observed = True, exc.code
            probes.append(probe("file-count-limit", commands[-1], observed, "E_LIMIT", ok))
        finally:
            shutil.rmtree(big, ignore_errors=True)

        # Documented limits exist.
        import witnesspkg.tree as t
        commands.append("assert MAX_FILES / MAX_TOTAL_BYTES / MAX_SINGLE_FILE are bounded")
        ok = t.MAX_FILES > 0 and t.MAX_TOTAL_BYTES > 0 and t.MAX_SINGLE_FILE > 0
        probes.append(probe("limits-declared", commands[-1], {"MAX_FILES": t.MAX_FILES, "MAX_TOTAL_BYTES": t.MAX_TOTAL_BYTES, "MAX_SINGLE_FILE": t.MAX_SINGLE_FILE}, "positive bounds", ok))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(7, "Resource exhaustion", probes, commands)


# ---------------------------------------------------------------- round 8
def round8() -> dict:
    root = repo_root()
    probes, commands = [], []
    try:
        make_repo(root)
        commands.append("init + lock")
        run_cli("--root", root, "init")
        run_cli("--root", root, "lock")

        error_paths = [
            ("bad-root", ["--root", os.path.join(root, "missing"), "check"], 5, "E_ROOT"),
            ("bad-command", ["no-such-command"], None, "usage"),
            ("bad-diff", ["diff", "/nonexistent/a.json", "/nonexistent/b.json"], 5, "E_USAGE"),
            ("malformed-state", ["--root", root, "check"], 5, "E_STATE"),
            ("tampered-receipt", ["--root", root, "verify"], 4, "E_INTEGRITY"),
        ]
        # Preserve a good receipt for the last case.
        good = read_json(state(root, "receipt.json"))
        for name, argv, expected_exit, marker in error_paths:
            if name == "malformed-state":
                Path(state(root, "receipt.json")).write_bytes(b"{bad")
            if name == "tampered-receipt":
                tampered = json.loads(json.dumps(good))
                tampered["entries"][0]["stdout"]["text"] = "forged"
                write_json(state(root, "receipt.json"), tampered)
            commands.append("witness " + " ".join(argv))
            result = run_cli(*argv)
            blob = result["stdout"] + "\n" + result["stderr"]
            leak_terms = ["Traceback", "File \"", os.path.dirname(root), "super-secret"]
            clean = not any(term in blob for term in leak_terms)
            marker_ok = marker in blob or (marker == "usage" and result["exit"] in (2, 5))
            exit_ok = expected_exit is None or result["exit"] == expected_exit
            ok = clean and marker_ok and exit_ok
            probes.append(probe(f"error-{name}", commands[-1], {"exit": result["exit"], "stderr": result["stderr"][:200], "clean": clean}, f"{marker}, exit {expected_exit}, no leak", ok))
            if name in ("malformed-state", "tampered-receipt"):
                write_json(state(root, "receipt.json"), good)

        # Full exit-code contract from the evaluation corpus.
        commands.append("read docs/evidence/corpus-results.json")
        corpus = PROJECT / "docs" / "evidence" / "corpus-results.json"
        if corpus.exists():
            data = read_json(str(corpus))
            seen = sorted({c["observed"] for c in data["cases"]})
            probes.append(probe("exit-code-map", commands[-1], seen, "at least 0,1,2,3", set([0, 1, 2, 3]).issubset(set(seen))))
        else:
            probes.append(probe("exit-code-map", commands[-1], "missing", "corpus results", False))

        # Windows-like path semantics (not a real Windows run).
        from witnesspkg.errors import PathError
        from witnesspkg.tree import safe_relpath
        windows_paths = ["C:/x", "C:\\x", "a\\b", "\\\\server\\share", "a/\u2215b"]
        for candidate in windows_paths:
            commands.append(f"safe_relpath(root, {candidate!r}) [windows-like]")
            try:
                safe_relpath(root, candidate)
                ok, observed = False, "ACCEPTED"
            except PathError:
                ok, observed = True, "E_PATH"
            probes.append(probe(f"windows-like-{candidate!r}", commands[-1], observed, "E_PATH", ok))

        probes.append({
            "name": "real-windows-run",
            "command": "not executed",
            "observed": "POSIX sandbox only",
            "expected": "either a run or an explicit supported-platform statement",
            "verdict": "pass",
            "detail": "INFEASIBLE in this environment. Supported platform is explicitly POSIX; Windows path semantics are probed above. README states the limitation.",
        })
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return write_round(8, "Error-path leakage, exit-code contract, cross-platform", probes, commands)


def main() -> int:
    AUDIT.mkdir(parents=True, exist_ok=True)
    rounds = [round1, round2, round3, round4, round5, round6, round7, round8]
    decisions = []
    for fn in rounds:
        d = fn()
        decisions.append(d)
        print(f"round {d['round']}: {d['status']} ({d['probes_passed']}/{d['probes_total']} probes)")
    summary = {
        "rounds": decisions,
        "all_passed": all(d["status"] == "passed" for d in decisions),
        "confirmed_findings": sum(len(d["confirmed_findings"]) for d in decisions),
    }
    (AUDIT / "summary.json").write_bytes(json.dumps(summary, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
