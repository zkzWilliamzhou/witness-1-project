"""Evaluation corpus: benign / real / flaky / env-mismatch / incomplete cases.

Requirements 8 and 9 from the adversarial griller. Each case is executable and
its expected verdict is asserted. Measured counts go to
docs/evidence/evaluation.md and corpus-results.json.

Case lifecycle: make_repo -> init -> prepare -> lock -> before_check -> mutate
-> check. `prepare` is allowed to edit the manifest because it runs BEFORE
lock; `mutate` must not edit the manifest, otherwise the "manifest changed"
inconclusive reason would contaminate the case. The one deliberate exception
is `deleted-entry`, whose subject IS a changed manifest.
"""

from __future__ import annotations

import json
import os
import shutil
import unittest
from pathlib import Path

from _helpers import cli, make_repo, repo, reset_state, state_path

CASES: list[dict] = []


def _case(name, kind, expected, *, prepare=None, before_check=None, mutate=None):
    CASES.append(
        {
            "name": name,
            "kind": kind,
            "expected": expected,
            "prepare": prepare or (lambda root: None),
            "before_check": before_check or (lambda root: None),
            "mutate": mutate or (lambda root: None),
        }
    )


def _write_manifest(root, transform):
    path = state_path(root, "manifest.json")
    with open(path, "rb") as handle:
        data = json.loads(handle.read().decode("utf-8"))
    transform(data)
    Path(path).write_bytes(json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n")


def _benign_comment(root):
    Path(root, "helper.py").write_text(
        "def payload():\n    return 'hello witness'\n# harmless edit\n", encoding="utf-8"
    )


def _benign_whitespace(root):
    Path(root, "echo.py").write_text(
        "\nfrom helper import payload\n\nprint(payload())\n", encoding="utf-8"
    )


def _real_stdout(root):
    Path(root, "helper.py").write_text("def payload():\n    return 'HELLO witness'\n", encoding="utf-8")


def _real_stderr(root):
    Path(root, "echo.py").write_text(
        "import sys\nfrom helper import payload\nprint(payload())\nprint('warning', file=sys.stderr)\n",
        encoding="utf-8",
    )


def _real_exit(root):
    Path(root, "echo.py").write_text("raise SystemExit(7)\n", encoding="utf-8")


def _prepare_file_output(root):
    Path(root, "echo.py").write_text(
        "from helper import payload\nopen('out.txt','w').write(payload())\n", encoding="utf-8"
    )
    _write_manifest(root, lambda d: d["entries"][0]["outputs"].update({"files": ["out.txt"]}))


def _prepare_short_timeout(root):
    _write_manifest(root, lambda d: d["entries"][0].update({"timeout_ms": 150}))


def _prepare_declared_env(root):
    _write_manifest(root, lambda d: d["entries"][0].update({"env": ["WITNESS_CORPUS_VAR"]}))


def _flaky_timeout(root):
    Path(root, "echo.py").write_text("import time; time.sleep(3)\n", encoding="utf-8")


def _set_env(root):
    os.environ["WITNESS_CORPUS_VAR"] = "a-value"


def _incomplete_manifest(root):
    Path(root, "surprise.txt").write_text("out of scope\n", encoding="utf-8")


def _missing_touched_file(root):
    Path(root, "helper.py").unlink()


def _deleted_entry(root):
    _write_manifest(root, lambda d: d.update({"entries": []}))


_case("baseline", "clean", 0)
_case("benign-comment", "benign", 0, mutate=_benign_comment)
_case("benign-whitespace", "benign", 0, mutate=_benign_whitespace)
_case("real-stdout-drift", "real", 1, mutate=_real_stdout)
_case("real-stderr-drift", "real", 1, mutate=_real_stderr)
_case("real-exit-drift", "real", 1, mutate=_real_exit)
_case("real-file-output-drift", "real", 1, prepare=_prepare_file_output, mutate=_real_stdout)
_case("flaky-timeout", "flaky", 2, prepare=_prepare_short_timeout, mutate=_flaky_timeout)
_case("env-mismatch", "env", 2, prepare=_prepare_declared_env, before_check=_set_env)
_case("incomplete-manifest", "incomplete", 3, mutate=_incomplete_manifest)
_case("missing-touched-file", "incomplete", 2, mutate=_missing_touched_file)
_case("deleted-entry", "incomplete", 2, mutate=_deleted_entry)


class TestCorpus(unittest.TestCase):
    def test_all_cases(self):
        results = []
        for case in CASES:
            with self.subTest(case=case["name"]):
                root = repo()
                try:
                    make_repo(root)
                    reset_state(root)
                    self.assertEqual(cli(root, "init")[0], 0)
                    case["prepare"](root)
                    self.assertEqual(cli(root, "lock")[0], 0)
                    case["before_check"](root)
                    case["mutate"](root)
                    code, out, err = cli(root, "check")
                    results.append(
                        {
                            "name": case["name"],
                            "kind": case["kind"],
                            "expected": case["expected"],
                            "observed": code,
                            "ok": code == case["expected"],
                        }
                    )
                    self.assertEqual(
                        code,
                        case["expected"],
                        f"{case['name']}: {out.decode('utf-8', 'replace')} {err.decode('utf-8', 'replace')}",
                    )
                finally:
                    os.environ.pop("WITNESS_CORPUS_VAR", None)
                    shutil.rmtree(root, ignore_errors=True)

        benign = [r for r in results if r["kind"] == "benign"]
        real = [r for r in results if r["kind"] == "real"]
        self.assertEqual(len(benign), 2)
        self.assertTrue(all(r["observed"] == 0 for r in benign), "false drift on benign change")
        self.assertEqual(len(real), 4)
        self.assertTrue(all(r["observed"] == 1 for r in real), "missed real drift")
        self.assertEqual(len(results), 12)
        summary = {
            "cases": results,
            "total": len(results),
            "false_positive_drift": sum(1 for r in benign if r["observed"] == 1),
            "missed_real_drift": sum(1 for r in real if r["observed"] != 1),
            "inconclusive_cases": sum(1 for r in results if r["observed"] == 2),
            "unverified_cases": sum(1 for r in results if r["observed"] == 3),
            "clean_cases": sum(1 for r in results if r["observed"] == 0),
        }
        out = Path(__file__).parent.parent / "docs" / "evidence" / "corpus-results.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(json.dumps(summary, sort_keys=True, indent=2).encode("utf-8") + b"\n")


if __name__ == "__main__":
    unittest.main()
