"""T-S1..T-S6: canonical, tree, manifest, sandbox, receipt."""

from __future__ import annotations

import json
import os
import unittest

from _helpers import PROJECT, cli, cli_raw, make_repo, repo, reset_state, state_path

from witnesspkg import TOOL_VERSION
from witnesspkg.canonical import (
    NORMALIZER_NAMES,
    canonical_bytes,
    normalize_output,
    redact,
    sha256_bytes,
    sha256_obj,
)
from witnesspkg.errors import PathError, WitnessError
from witnesspkg.manifest import derive, derive_touches, from_json, load
from witnesspkg.receipt import build, chain_problems, compute_root, env_fingerprint
from witnesspkg.sandbox import run
from witnesspkg.tree import TreeSnapshot, diff, safe_relpath, scan, write_atomic


class TestCanonical(unittest.TestCase):
    def test_T_S5_3_deterministic(self):
        obj = {"b": 1, "a": [1, {"z": None, "y": "é"}]}
        self.assertEqual(canonical_bytes(obj), canonical_bytes(obj))
        self.assertEqual(sha256_obj(obj), sha256_obj({"a": [1, {"y": "é", "z": None}], "b": 1}))

    def test_T_S5_2_redaction_before_normalisation(self):
        text = "token ghp_abcdefghijklmnop1234 and API_KEY=supersecretvalue1234567890"
        redacted, rules = redact(text, {"API_KEY": "supersecretvalue1234567890"})
        self.assertNotIn("ghp_abcdefghijklmnop1234", redacted)
        self.assertNotIn("supersecretvalue1234567890", redacted)
        self.assertIn("$ENV:API_KEY", redacted)
        self.assertIn("ghp", rules)
        self.assertIn("env", rules)

    def test_T_S5_2_high_entropy(self):
        text = "Bearer abcDEF0123456789xyzXYZ0123456789abcd"
        redacted, rules = redact(text, {})
        self.assertNotIn("abcDEF0123456789xyzXYZ0123456789abcd", redacted)

    def test_T_S5_2_entropy_with_separator_and_hash_preserved(self):
        secret = "ZaQ1WsXcDe2RfVbGt3YhNjU mIkOlP0ABCDEFGH12345678"
        digest = "a" * 40 + "f" * 24  # bare hex digest: a hash, not a credential
        redacted, rules = redact(f"{secret} {digest}", {})
        self.assertNotIn(secret, redacted)
        self.assertIn(digest, redacted, "bare hex digests must not be redacted")
        self.assertIn("entropy", rules)

    def test_T_S5_1_normaliser_order_is_fixed(self):
        self.assertEqual(
            NORMALIZER_NAMES,
            ("line_endings", "ansi", "paths", "timestamps", "hex_addresses", "uuids"),
        )
        raw = "\x1b[31m2026-11-10T12:00:00Z 0xdeadbeef\r\n"
        out, rules, applied = normalize_output(raw, {}, list(NORMALIZER_NAMES), {})
        self.assertNotIn("\x1b", out)
        self.assertIn("$TIMESTAMP", out)
        self.assertIn("$HEXADDR", out)
        self.assertNotIn("\r", out)
        self.assertEqual(applied, list(NORMALIZER_NAMES))
        self.assertEqual(rules, [])

    def test_T_S5_4_paths_replaced_longest_first(self):
        out, _, _ = normalize_output(
            "/tmp/a /tmp/a/b", {}, ["paths"], {"/tmp/a": "$ROOT", "/tmp/a/b": "$ROOT/sub"}
        )
        self.assertIn("$ROOT/sub", out)

    def test_T_S1_3_no_nan(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"x": float("nan")})


class TestPathsAndTree(unittest.TestCase):
    def test_T_S3_4_rejects_traversal_and_absolute(self):
        root = repo()
        try:
            for bad in ("../x", "a/../b", "/etc/passwd", "C:/x", "a\\b", "a//b", "a/\u2215b", "a\x00b", "", ".", "\udcff\udcfe"):
                with self.subTest(bad=bad), self.assertRaises(PathError):
                    safe_relpath(root, bad)
            self.assertEqual(safe_relpath(root, "a/b.py"), "a/b.py")
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S2_4_symlinks_recorded_never_followed(self):
        root = repo()
        try:
            make_repo(root)
            outside = os.path.join(root, "..", "witness-outside-target")
            with open(outside, "w", encoding="utf-8") as handle:
                handle.write("secret")
            os.symlink(outside, os.path.join(root, "link.txt"))
            snap = scan(root)
            self.assertIn("link.txt", snap.symlinks)
            self.assertNotIn("link.txt", snap.files)
            self.assertNotIn("outside", " ".join(snap.files))
            self.assertEqual(len(snap.root_hash), 64)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)
            try:
                os.unlink(outside)
            except OSError:
                pass

    def test_T_S2_4_state_dirs_excluded(self):
        root = repo()
        try:
            make_repo(root)
            os.makedirs(os.path.join(root, ".witness"))
            with open(os.path.join(root, ".witness", "manifest.json"), "w") as handle:
                handle.write("{}")
            os.makedirs(os.path.join(root, ".git"))
            with open(os.path.join(root, ".git", "config"), "w") as handle:
                handle.write("x")
            snap = scan(root)
            self.assertNotIn(".witness/manifest.json", snap.files)
            self.assertNotIn(".git/config", snap.files)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S2_2_atomic_write(self):
        root = repo()
        try:
            path = os.path.join(root, "state.json")
            write_atomic(path, b"first")
            write_atomic(path, b"second")
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), b"second")
            self.assertFalse(any(n.startswith(".witness-tmp-") for n in os.listdir(root)))
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S7_4_tree_diff(self):
        old = TreeSnapshot(files={"a": {"sha": "1", "size": 1, "exec": False}})
        new = TreeSnapshot(files={"a": {"sha": "2", "size": 1, "exec": False}, "b": {"sha": "3", "size": 1, "exec": False}})
        self.assertEqual(diff(old, new), [{"path": "a", "change": "modified"}, {"path": "b", "change": "added"}])


class TestManifest(unittest.TestCase):
    def test_T_S3_3_derive_and_import_graph(self):
        root = repo()
        try:
            make_repo(root)
            manifest = derive(root)
            self.assertEqual(len(manifest.entries), 1)
            entry = manifest.entries[0]
            self.assertEqual(entry.id, "readme-01")
            self.assertEqual(entry.argv, ["python", "echo.py"])
            self.assertEqual(entry.touches, ["echo.py", "helper.py"])
            self.assertEqual(entry.origin, "derived")
            self.assertEqual(derive_touches(root, "echo.py"), ["echo.py", "helper.py"])
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S3_2_missing_declaration_refused(self):
        root = repo()
        try:
            make_repo(root)
            base = derive(root).to_json()
            del base["entries"][0]["outputs"]
            with self.assertRaises(WitnessError):
                from_json(base, root)
            base = derive(root).to_json()
            del base["entries"][0]["timeout_ms"]
            with self.assertRaises(WitnessError):
                from_json(base, root)
            base = derive(root).to_json()
            del base["entries"][0]["network"]
            with self.assertRaises(WitnessError):
                from_json(base, root)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S3_1_invalid_fields(self):
        root = repo()
        try:
            make_repo(root)
            cases = [
                ("id", "Bad ID!"),
                ("argv", []),
                ("timeout_ms", 0),
                ("network", "maybe"),
                ("normalize", ["unknown"]),
                ("max_bytes", 999999999),
                ("env", ["BAD-NAME"]),
            ]
            for field, value in cases:
                with self.subTest(field=field):
                    data = derive(root).to_json()
                    data["entries"][0][field] = value
                    with self.assertRaises(WitnessError):
                        from_json(data, root)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S3_4_manifest_path_escape(self):
        root = repo()
        try:
            make_repo(root)
            data = derive(root).to_json()
            data["entries"][0]["touches"] = ["../escape"]
            with self.assertRaises(PathError):
                from_json(data, root)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S3_1_unknown_version(self):
        root = repo()
        try:
            make_repo(root)
            with self.assertRaises(WitnessError):
                from_json({"version": 99, "entries": []}, root)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)


class TestSandboxAndReceipt(unittest.TestCase):
    def test_T_S4_1_T_S4_2_run_and_capture(self):
        root = repo()
        try:
            make_repo(root)
            manifest = derive(root)
            snap = scan(root)
            obs = run(manifest.entries[0], root, snap)
            self.assertEqual(obs["status"], "ok", obs["reason"])
            self.assertEqual(obs["exit_code"], 0)
            self.assertIn("hello witness", obs["stdout"])
            self.assertIn("$ROOT", obs["path_replacements"].values())
            self.assertNotIn("PYTHONPATH", obs["redaction_input"])
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S4_6_timeout_is_inconclusive(self):
        root = repo()
        try:
            make_repo(root, echo="import time; time.sleep(5); print('late')")
            manifest = derive(root)
            manifest.entries[0].timeout_ms = 200
            snap = scan(root)
            obs = run(manifest.entries[0], root, snap)
            self.assertEqual(obs["status"], "inconclusive")
            self.assertEqual(obs["reason"], "timeout")
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S4_6_command_failure_is_inconclusive_entry(self):
        root = repo()
        try:
            make_repo(root, echo="raise SystemExit(7)")
            manifest = derive(root)
            snap = scan(root)
            obs = run(manifest.entries[0], root, snap)
            self.assertEqual(obs["exit_code"], 7)
            receipt = build([{**obs, "stdin_text": ""}], manifest, snap, "fp")
            self.assertEqual(receipt["entries"][0]["status"], "ok")
            self.assertEqual(receipt["entries"][0]["exit_code"], 7)
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S4_6_output_cap_is_inconclusive(self):
        root = repo()
        try:
            make_repo(root, echo="print('A'*5000)")
            manifest = derive(root)
            manifest.entries[0].max_bytes = 500
            snap = scan(root)
            obs = run(manifest.entries[0], root, snap)
            self.assertEqual(obs["status"], "inconclusive")
            self.assertEqual(obs["reason"], "output-truncated")
            self.assertTrue(obs["truncated"])
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S6_4_T_S6_5_chain_and_tamper(self):
        root = repo()
        try:
            make_repo(root)
            manifest = derive(root)
            snap = scan(root)
            o1 = {**run(manifest.entries[0], root, snap), "stdin_text": ""}
            manifest.entries.append(
                __import__("witnesspkg.manifest", fromlist=["Entry"]).Entry(
                    id="second", argv=["python", "echo.py"], timeout_ms=5000,
                    touches=manifest.entries[0].touches, network="deny",
                    outputs={"stdout": "exact", "stderr": "exact", "exit": "exact", "files": []},
                    normalize=[], origin="derived",
                )
            )
            o2 = {**run(manifest.entries[1], root, snap), "stdin_text": ""}
            receipt = build([o1, o2], manifest, snap, "fp")
            self.assertEqual(chain_problems(receipt), [])
            self.assertEqual(receipt["entries"][0]["prev"], "0" * 64)
            self.assertEqual(receipt["entries"][1]["prev"], receipt["entries"][0]["hash"])
            self.assertEqual(receipt["root"], compute_root(receipt))

            tampered = json.loads(json.dumps(receipt))
            tampered["entries"][0]["stdout"]["text"] = "forged"
            self.assertTrue(chain_problems(tampered))
            reordered = json.loads(json.dumps(receipt))
            reordered["entries"].reverse()
            self.assertTrue(chain_problems(reordered))
            metadata = json.loads(json.dumps(receipt))
            metadata["tool_version"] = "9.9.9"
            self.assertTrue(chain_problems(metadata))
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S5_4_ignore_policy_recorded(self):
        root = repo()
        try:
            make_repo(root)
            manifest = derive(root)
            manifest.entries[0].outputs["stdout"] = "ignore"
            snap = scan(root)
            obs = {**run(manifest.entries[0], root, snap), "stdin_text": ""}
            receipt = build([obs], manifest, snap, "fp")
            self.assertIn("stdout", receipt["entries"][0]["ignored_fields"])
            self.assertEqual(receipt["entries"][0]["stdout"]["text"], "")
        finally:
            import shutil

            shutil.rmtree(root, ignore_errors=True)

    def test_T_S6_2_fingerprint_has_no_values(self):
        root = repo()
        try:
            os.environ["WITNESS_TEST_SECRET"] = "do-not-leak-1234567890"
            make_repo(root)
            manifest = derive(root)
            manifest.entries[0].env = ["WITNESS_TEST_SECRET"]
            fp = env_fingerprint(manifest)
            self.assertNotIn("do-not-leak", fp)
            self.assertEqual(len(fp), 64)
        finally:
            os.environ.pop("WITNESS_TEST_SECRET", None)
            import shutil

            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
