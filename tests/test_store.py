"""Contract tests at the Store seam — run against BOTH concrete adapters.

Two adapters make the seam real: DiskStore (production) and MemoryStore
(required boundary). The same assertions run on each; a divergence is a
refactor regression. These tests also protect the behaviour-preservation
oracle used by docs/09-refactor.md.
"""

from __future__ import annotations

import json
import os
import shutil
import unittest
from pathlib import Path

from _helpers import make_repo, repo

from witnesspkg import store
from witnesspkg.errors import StateError, UsageError
from witnesspkg.manifest import derive
from witnesspkg.tree import TreeSnapshot, scan


def adapters(root: str):
    return [store.DiskStore(root), store.MemoryStore(root)]


class StoreContract(unittest.TestCase):
    def _check_adapter(self, adapter, root: str):
        make_repo(root)

        # Empty state has the same error taxonomy on both adapters.
        with self.assertRaises(StateError) as ctx:
            adapter.read("receipt.json")
        self.assertEqual(str(ctx.exception), "state file is missing")
        with self.assertRaises(StateError) as ctx:
            adapter.manifest()
        self.assertEqual(str(ctx.exception), "manifest is missing")

        manifest = derive(root)
        adapter.write("manifest.json", manifest.to_json())
        loaded = adapter.manifest()
        self.assertEqual(loaded.to_json(), manifest.to_json())
        self.assertEqual(loaded.sha(), manifest.sha())

        snapshot = scan(root)
        adapter.write("tree.json", snapshot.to_json())
        self.assertEqual(adapter.tree().root_hash, snapshot.root_hash)
        self.assertIsInstance(adapter.tree(), TreeSnapshot)

        receipt = {
            "version": 1, "tool_version": "1.0.0", "manifest_sha": "a",
            "tree_root": "b", "env_fingerprint": "c", "normalizers_version": "n1",
            "entries": [], "root": "deliberately-wrong",
        }
        adapter.write("receipt.json", receipt)
        self.assertEqual(adapter.receipt(), receipt)
        self.assertEqual(adapter.integrity_problems(receipt), ["receipt root mismatch"])

        verdict = {"exit_code": 0, "observed": []}
        adapter.write("report.json", verdict)
        self.assertEqual(adapter.report(), verdict)

        with self.assertRaises(UsageError):
            adapter.path("not-a-state-file")

        # Canonical bytes are identical on both adapters.
        if isinstance(adapter, store.MemoryStore):
            self.assertEqual(adapter._bytes["report.json"], b'{"exit_code":0,"observed":[]}\n')

    def test_disk_and_memory_satisfy_the_same_contract(self):
        root = repo()
        try:
            for adapter in adapters(root):
                with self.subTest(adapter=type(adapter).__name__):
                    shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)
                    self._check_adapter(adapter, root)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_malformed_state_same_error(self):
        root = repo()
        try:
            for adapter in adapters(root):
                with self.subTest(adapter=type(adapter).__name__):
                    if isinstance(adapter, store.DiskStore):
                        adapter.ensure()
                        Path(adapter.path("receipt.json")).write_bytes(b"{bad")
                    else:
                        adapter._bytes["receipt.json"] = b"{bad"
                    with self.assertRaises(StateError) as ctx:
                        adapter.read("receipt.json")
                    self.assertEqual(str(ctx.exception), "state file is unreadable")
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_manifest_bytes_parser_matches_disk_loader(self):
        root = repo()
        try:
            make_repo(root)
            raw = json.dumps(derive(root).to_json(), sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
            from witnesspkg.manifest import load, loads

            disk = store.DiskStore(root)
            disk.write("manifest.json", json.loads(raw.decode("utf-8")))
            self.assertEqual(load(disk.path("manifest.json"), disk.root).to_json(), loads(raw, root).to_json())
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_deletion_test_is_recorded(self):
        # The architecture ledger records the deletion test BEFORE refactor.
        text = Path(__file__).parent.parent.joinpath("docs", "04-architecture.md").read_text(encoding="utf-8")
        self.assertIn("Deletion test", text)
        self.assertIn("reappears", text)
        self.assertIn("two concrete adapters", text.lower())


if __name__ == "__main__":
    unittest.main()
