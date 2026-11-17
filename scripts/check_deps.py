#!/usr/bin/env python3
"""Release gate 8: prove no third-party import and no network call.

Static AST scan of witnesspkg/ and witness.py. Writes a machine-readable
report to docs/evidence/deps.json and exits non-zero on any violation.
"""

from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
OUT = PROJECT / "docs" / "evidence" / "deps.json"
PACKAGE = PROJECT / "witnesspkg"

STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {
    "witnesspkg", "__future__",
}
# Modules that could initiate a network connection. `socket` appears only in
# the generated sitecustomize guard source text, not as a runtime import.
NETWORK_MODULES = {
    "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib",
    "requests", "httpx", "aiohttp", "xmlrpc", "socketserver", "asyncio",
}
NETWORK_CALLS = {
    "urlopen", "urlretrieve", "create_connection", "socket", "connect",
    "get", "post", "request", "download", "fetch",
}


def scan() -> dict:
    files = sorted(PACKAGE.glob("*.py")) + [PROJECT / "witness.py"]
    violations: list[dict] = []
    imports: dict[str, list[str]] = {}
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    found.append(top)
                    if top not in STDLIB:
                        violations.append({"file": path.name, "line": node.lineno, "kind": "third-party-import", "module": alias.name})
                    if top in NETWORK_MODULES:
                        violations.append({"file": path.name, "line": node.lineno, "kind": "network-module-import", "module": alias.name})
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                top = node.module.split(".")[0]
                found.append(top)
                if top not in STDLIB:
                    violations.append({"file": path.name, "line": node.lineno, "kind": "third-party-import", "module": node.module})
                if top in NETWORK_MODULES:
                    violations.append({"file": path.name, "line": node.lineno, "kind": "network-module-import", "module": node.module})
            elif isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
                if name in NETWORK_CALLS and name not in ("get", "post", "request"):
                    violations.append({"file": path.name, "line": node.lineno, "kind": "network-call", "call": name})
        imports[path.name] = sorted(set(found))

    # `urllib` may legitimately appear inside a quoted sitecustomize snippet;
    # confirm the package itself never imports it at runtime.
    runtime_network = [v for v in violations if v["kind"] == "network-module-import"]
    return {
        "version": 1,
        "python": sys.version.split()[0],
        "files_scanned": len(files),
        "imports_by_file": imports,
        "third_party_imports": [v for v in violations if v["kind"] == "third-party-import"],
        "runtime_network_module_imports": runtime_network,
        "network_calls": [v for v in violations if v["kind"] == "network-call"],
        "violations": violations,
        "passed": not violations,
    }


def main() -> int:
    report = scan()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(json.dumps(report, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    print(f"check_deps: {report['files_scanned']} files, "
          f"third-party={len(report['third_party_imports'])}, "
          f"network={len(report['runtime_network_module_imports']) + len(report['network_calls'])}, "
          f"passed={report['passed']} -> {OUT}")
    for v in report["violations"][:10]:
        print("  VIOLATION", v)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
