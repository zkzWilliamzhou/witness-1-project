"""CLI adapter: parsing, dispatch, and the single place errors are rendered.

All `.witness/` state goes through the Store interface. No command in this
module constructs a state path, opens a state file, or chooses an encoding.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from . import TOOL_VERSION
from .compare import classify, diff_receipts
from .errors import EXIT_OK, IntegrityError, StateError, RootError, WitnessError
from .manifest import derive
from .receipt import build, env_fingerprint
from .report import render
from .sandbox import run
from .store import make_store, read_receipt_file
from .tree import TreeSnapshot, scan


def _root(value: str) -> str:
    if not value or "\x00" in value or not os.path.isdir(value):
        raise RootError("root is not a directory")
    return os.path.realpath(value)


def _observe(manifest, root: str, snapshot: TreeSnapshot) -> list[dict[str, Any]]:
    observations = []
    for entry in manifest.entries:
        observation = run(entry, root, snapshot)
        observation["stdin_text"] = entry.stdin
        observations.append(observation)
    return observations


def _summary_lock(receipt: dict[str, Any]) -> bytes:
    inconclusive = sum(1 for e in receipt["entries"] if e["status"] != "ok")
    lines = [
        f"witness {TOOL_VERSION} locked {len(receipt['entries'])} entries",
        f"manifest     {receipt['manifest_sha']}",
        f"tree         {receipt['tree_root']}",
        f"env          {receipt['env_fingerprint']}",
        f"root         {receipt['root']}",
        f"inconclusive {inconclusive}",
    ]
    if inconclusive:
        lines.append("Some entries could not be verified. Run 'witness check' for details.")
    return ("\n".join(lines) + "\n").encode("utf-8", "replace")


def _cmd_init(args: argparse.Namespace) -> int:
    root = _root(args.root)
    store = make_store(root)
    manifest = derive(root)
    store.write("manifest.json", manifest.to_json())
    out = [
        f"witness {TOOL_VERSION} initialised at {store.path('manifest.json')}",
        f"derived {len(manifest.entries)} entries from README blocks tagged 'witness'",
    ]
    if not manifest.entries:
        out.append("No tagged commands found. Add a ```bash witness fence to README.md, or edit the manifest.")
        out.append("An empty manifest still records the tree; every later change will be reported as unverified.")
    sys.stdout.buffer.write(("\n".join(out) + "\n").encode("utf-8", "replace"))
    return EXIT_OK


def _cmd_lock(args: argparse.Namespace) -> int:
    root = _root(args.root)
    store = make_store(root)
    manifest = store.manifest()
    snapshot = scan(root)
    fingerprint = env_fingerprint(manifest)
    observations = _observe(manifest, root, snapshot)
    receipt = build(observations, manifest, snapshot, fingerprint)
    store.write("tree.json", snapshot.to_json())
    store.write("receipt.json", receipt)
    sys.stdout.buffer.write(_summary_lock(receipt))
    return EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    root = _root(args.root)
    store = make_store(root)
    manifest = store.manifest()
    locked_tree = store.tree()
    receipt = store.receipt()
    problems = store.integrity_problems(receipt)
    if problems:
        raise IntegrityError("receipt hash chain is broken")

    current_tree = scan(root)
    fingerprint = env_fingerprint(manifest)
    observations = _observe(manifest, root, current_tree)
    current = build(observations, manifest, current_tree, fingerprint)
    verdict = classify(
        receipt,
        current,
        current_tree,
        locked_tree,
        manifest.sha(),
        fingerprint,
        manifest.all_touches(),
    )
    store.write("report.json", verdict)
    text, exit_code = render(verdict, as_json=args.json)
    stream = sys.stdout.buffer if exit_code == EXIT_OK else sys.stdout.buffer
    stream.write(text)
    return exit_code


def _cmd_verify(args: argparse.Namespace) -> int:
    root = _root(args.root)
    store = make_store(root)
    manifest = store.manifest()
    receipt = store.read("receipt.json")
    tree_data = store.read("tree.json")
    if not isinstance(receipt, dict) or not isinstance(tree_data, dict):
        raise StateError("state is not an object")
    problems = store.integrity_problems(receipt)
    current_root = scan(root).root_hash
    if receipt.get("tree_root") != tree_data.get("root_hash"):
        problems.append("tree file disagrees with receipt")
    if receipt.get("tree_root") != current_root:
        problems.append("repository no longer matches the locked tree")
    if receipt.get("manifest_sha") != manifest.sha():
        problems.append("manifest no longer matches the receipt")
    if problems:
        raise IntegrityError("receipt failed integrity verification")
    sys.stdout.buffer.write(
        f"witness {TOOL_VERSION} verified: chain, root, tree and manifest agree\n".encode("utf-8")
    )
    return EXIT_OK


def _cmd_diff(args: argparse.Namespace) -> int:
    left = read_receipt_file(args.left)
    right = read_receipt_file(args.right)
    verdict = diff_receipts(left, right)
    text, exit_code = render(verdict, as_json=args.json)
    sys.stdout.buffer.write(text)
    return exit_code


def _cmd_report(args: argparse.Namespace) -> int:
    root = _root(args.root)
    store = make_store(root)
    verdict = store.report()
    text, exit_code = render(verdict, as_json=args.json)
    sys.stdout.buffer.write(text)
    return exit_code


def _cmd_version(args: argparse.Namespace) -> int:
    sys.stdout.buffer.write(f"witness {TOOL_VERSION}\n".encode("utf-8"))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="witness",
        description="Observable behaviour receipts for AI-assisted patches.",
    )
    # Accepted before or after the subcommand. A subcommand value wins.
    parser.add_argument("--root", default=".", help="repository root (default: cwd)")
    sub = parser.add_subparsers(dest="command")

    def with_root(name: str, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--root", dest="sub_root", default=None, help="repository root (overrides global)")
        return p

    with_root("init", "derive .witness/manifest.json from README witness blocks")
    with_root("lock", "record a receipt for the current tree")
    check = with_root("check", "replay the manifest and compare with the locked receipt")
    check.add_argument("--json", action="store_true", help="machine-readable report")
    with_root("verify", "verify receipt chain, root, tree and manifest")
    diff = sub.add_parser("diff", help="compare two receipt files without executing")
    diff.add_argument("left")
    diff.add_argument("right")
    diff.add_argument("--json", action="store_true")
    report = with_root("report", "print the last saved verdict")
    report.add_argument("--json", action="store_true")
    version = sub.add_parser("version", help="print the tool version")
    version.set_defaults(sub_root=None)
    diff.set_defaults(sub_root=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    override = getattr(args, "sub_root", None)
    if override is not None:
        args.root = override
    handlers = {
        "init": _cmd_init,
        "lock": _cmd_lock,
        "check": _cmd_check,
        "verify": _cmd_verify,
        "diff": _cmd_diff,
        "report": _cmd_report,
        "version": _cmd_version,
    }
    if not args.command:
        parser.print_help()
        return 0
    try:
        return handlers[args.command](args)
    except WitnessError as exc:
        sys.stderr.buffer.write(exc.render())
        return exc.exit_code
    except SystemExit:
        raise
    except BaseException:
        # No exception internals, paths, or environment values may leak.
        sys.stderr.buffer.write(
            b"E_INTERNAL: unexpected failure\nRe-run with a clean state directory.\n"
        )
        return 5
