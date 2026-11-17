"""T-S7, T-S8, T-S2: end-to-end CLI, verdicts, exit codes, error disclosure."""

from __future__ import annotations

import json
import os
import shutil
import unittest
from pathlib import Path

from _helpers import cli, cli_raw, make_repo, repo, reset_state, state_path

from witnesspkg.compare import classify
from witnesspkg.tree import TreeSnapshot


def _json_state(root: str, name: str) -> dict:
    with open(state_path(root, name), "rb") as handle:
        return json.loads(handle.read().decode("utf-8"))


def _write_state(root: str, name: str, obj: dict) -> None:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with open(state_path(root, name), "wb") as handle:
        handle.write(data + b"\n")


class TestEndToEnd(unittest.TestCase):
    def _locked(self, root: str):
        reset_state(root)
        code, out, err = cli(root, "init")
        self.assertEqual(code, 0, err.decode("utf-8", "replace"))
        code, out, err = cli(root, "lock")
        self.assertEqual(code, 0, err.decode("utf-8", "replace"))
        self.assertIn(b"locked", out)
        return out

    def test_T_S7_1_baseline_is_clean(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            code, out, err = cli(root, "check")
            self.assertEqual(code, 0, out.decode("utf-8", "replace") + err.decode("utf-8", "replace"))
            self.assertIn(b"unchanged (1)", out)
            self.assertIn(b"drift (0)", out)
            self.assertIn(b"inconclusive (0)", out)
            self.assertIn(b"unverified (0)", out)
            self.assertIn(b"exit: 0 CLEAN", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_1_benign_change_is_not_drift(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "helper.py").write_text(
                "def payload():\n    return 'hello witness'\n# benign comment\n", encoding="utf-8"
            )
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 0, out.decode("utf-8", "replace"))
            self.assertIn(b"drift (0)", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_3_real_drift(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "helper.py").write_text(
                "def payload():\n    return 'HELLO witness'\n", encoding="utf-8"
            )
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 1)
            self.assertIn(b"drift (1)", out)
            self.assertIn(b"changed: stdout", out)
            self.assertIn(b"exit: 1 DRIFT", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_4_bypass_is_unverified_not_clean(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "surprise.txt").write_text("agent added this\n", encoding="utf-8")
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 3)
            self.assertIn(b"unverified (1)", out)
            self.assertIn(b"surprise.txt (added)", out)
            self.assertIn(b"exit: 3 UNVERIFIED", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_6_precedence_drift_beats_unverified(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "helper.py").write_text("def payload():\n    return 'changed'\n", encoding="utf-8")
            Path(root, "surprise.txt").write_text("x", encoding="utf-8")
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 1)
            self.assertIn(b"drift (1)", out)
            self.assertIn(b"unverified (1)", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_2_environment_mismatch_is_inconclusive(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            manifest = _json_state(root, "manifest.json")
            manifest["entries"][0]["env"] = ["WITNESS_NEW_VAR"]
            _write_state(root, "manifest.json", manifest)
            os.environ["WITNESS_NEW_VAR"] = "some-value"
            try:
                code, out, _ = cli(root, "check")
                self.assertEqual(code, 2, out.decode("utf-8", "replace"))
                self.assertIn(b"inconclusive", out)
                self.assertIn(b"exit: 2 INCONCLUSIVE", out)
            finally:
                os.environ.pop("WITNESS_NEW_VAR", None)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_2_inconclusive_precedes_drift(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "helper.py").write_text("def payload():\n    return 'changed'\n", encoding="utf-8")
            Path(root, "echo.py").write_text("import time; time.sleep(3)", encoding="utf-8")
            manifest = _json_state(root, "manifest.json")
            manifest["entries"][0]["timeout_ms"] = 150
            _write_state(root, "manifest.json", manifest)
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 2, out.decode("utf-8", "replace"))
            self.assertIn(b"exit: 2 INCONCLUSIVE", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_6_ignored_policy_is_visible(self):
        root = repo()
        try:
            make_repo(root)
            reset_state(root)
            self.assertEqual(cli(root, "init")[0], 0)
            manifest = _json_state(root, "manifest.json")
            manifest["entries"][0]["outputs"]["stdout"] = "ignore"
            _write_state(root, "manifest.json", manifest)
            self.assertEqual(cli(root, "lock")[0], 0)
            code, out, _ = cli(root, "check")
            self.assertEqual(code, 0, out.decode("utf-8", "replace"))
            self.assertIn(b"ignored fields (1)", out)
            self.assertIn(b"readme-01.stdout", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_8_json_is_machine_readable(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            Path(root, "helper.py").write_text("def payload():\n    return 'HELLO'\n", encoding="utf-8")
            code, out, _ = cli(root, "check", "--json")
            self.assertEqual(code, 1)
            verdict = json.loads(out.decode("utf-8"))
            for key in ("observed", "unchanged", "ignored", "inconclusive", "unverified", "unknown", "exit_code"):
                self.assertIn(key, verdict)
            self.assertEqual(len(verdict["observed"]), 1)
            self.assertEqual(verdict["observed"][0]["fields"], ["stdout"])
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_7_diff_two_receipts_no_execution(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            left = os.path.join(root, "left.json")
            right = os.path.join(root, "right.json")
            shutil.copy2(state_path(root, "receipt.json"), left)
            Path(root, "helper.py").write_text("def payload():\n    return 'HELLO'\n", encoding="utf-8")
            code, _, err = cli(root, "lock")
            self.assertEqual(code, 0, err.decode("utf-8", "replace"))
            shutil.copy2(state_path(root, "receipt.json"), right)
            code, out, _ = cli_raw("diff", left, right)
            self.assertEqual(code, 1, out.decode("utf-8", "replace"))
            self.assertIn(b"tree comparison not performed", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S6_5_verify_detects_tamper(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            code, out, _ = cli(root, "verify")
            self.assertEqual(code, 0, out.decode("utf-8", "replace"))
            receipt = _json_state(root, "receipt.json")
            receipt["entries"][0]["stdout"]["text"] = "forged"
            _write_state(root, "receipt.json", receipt)
            code, _, err = cli(root, "verify")
            self.assertEqual(code, 4)
            self.assertIn(b"E_INTEGRITY", err)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S2_3_malformed_state(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            with open(state_path(root, "receipt.json"), "wb") as handle:
                handle.write(b"{not json")
            code, _, err = cli(root, "check")
            self.assertEqual(code, 5)
            self.assertIn(b"E_STATE", err)
            self.assertNotIn(b"Traceback", err)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S8_1_no_leakage(self):
        root = repo()
        try:
            make_repo(root)
            os.environ["WITNESS_LEAK_VALUE"] = "super-secret-env-value-1234567890"
            try:
                self._locked(root)
                code, _, err = cli(root, "--help")
                bad_root = os.path.join(root, "does-not-exist")
                code2, out2, err2 = cli(bad_root, "check")
                self.assertEqual(code2, 5)
                blob = out2 + err2
                self.assertNotIn(b"super-secret-env-value-1234567890", blob)
                self.assertNotIn(b"Traceback", blob)
                self.assertNotIn(os.fsencode(os.path.dirname(root)), blob.replace(os.fsencode(root), b""))
                self.assertIn(b"E_ROOT", err2)
            finally:
                os.environ.pop("WITNESS_LEAK_VALUE", None)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S8_1_usage_error(self):
        code, out, err = cli_raw("no-such-command")
        self.assertIn(code, (2, 5))
        self.assertNotIn(b"Traceback", out + err)

    def test_T_S1_1_both_entry_points(self):
        import subprocess
        import sys

        from _helpers import PROJECT

        env = dict(os.environ)
        env["PYTHONPATH"] = str(PROJECT)
        root = repo()
        try:
            make_repo(root)
            proc = subprocess.run(
                [sys.executable, str(PROJECT / "witness.py"), "--root", root, "version"],
                cwd=str(PROJECT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn(b"witness", proc.stdout)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_T_S1_2_no_third_party_import(self):
        import ast
        import sys
        from pathlib import Path

        import sysconfig

        stdlib = set(sysconfig.get_paths().get("stdlib", "").split(os.pathsep))
        allowed = set(getattr(sys, "stdlib_module_names", ())) | {"witnesspkg"}
        for path in sorted((Path(__file__).parent.parent / "witnesspkg").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertIn(alias.name.split(".")[0], allowed, f"{path.name}: {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    self.assertIn(node.module.split(".")[0], allowed, f"{path.name}: {node.module}")

    def test_T_S8_2_disclaimer_present(self):
        root = repo()
        try:
            make_repo(root)
            self._locked(root)
            code, out, _ = cli(root, "check")
            self.assertIn(b"does not prove correctness", out)
            self.assertIn(b"must never replace tests", out)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
