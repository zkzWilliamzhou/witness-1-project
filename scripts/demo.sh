#!/usr/bin/env bash
# Unattended 30-second demo. No network, no manual steps, no install.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
export WITNESS_PROJECT="$ROOT"

echo "== witness demo (offline, deterministic) =="

python3 - <<'PY'
import os
import pathlib
import shutil
import subprocess
import sys
import time

# Subprocesses write straight to the fd; keep our narration in order.
sys.stdout.reconfigure(line_buffering=True)
t0 = time.perf_counter()
PROJECT = pathlib.Path(os.environ["WITNESS_PROJECT"])
DEMO = PROJECT / "examples" / "demo-repo"
env = dict(os.environ)
env["PYTHONPATH"] = str(PROJECT)
env["LC_ALL"] = "C"
env["TZ"] = "UTC"


def run(*args):
    r = subprocess.run(
        [sys.executable, str(PROJECT / "witness.py"), *args],
        cwd=str(DEMO), env=env, capture_output=True, timeout=25,
    )
    sys.stdout.buffer.write(r.stdout)
    sys.stderr.buffer.write(r.stderr)
    return r.returncode


# Reset to a pristine demo tree.
(DEMO / "README.md").write_text(
    "# demo\n\n```bash witness\npython echo.py\n```\n", encoding="utf-8"
)
(DEMO / "echo.py").write_text("from helper import payload\nprint(payload())\n", encoding="utf-8")
(DEMO / "helper.py").write_text(
    "def payload():\n    return 'hello witness'\n# stable\n", encoding="utf-8"
)
(DEMO / "note.txt").write_text("an untouched file\n", encoding="utf-8")
shutil.rmtree(DEMO / ".witness", ignore_errors=True)

print("\n-- 1. init (derive manifest from README) --")
assert run("init") == 0
print("\n-- 2. lock (record the baseline receipt) --")
assert run("lock") == 0
print("\n-- 3. check (unchanged tree) --")
assert run("check") == 0

print("\n-- 4. an agent silently changes a user-visible string --")
(DEMO / "helper.py").write_text(
    "def payload():\n    return 'HELLO witness'\n", encoding="utf-8"
)
code = run("check")
print(f"\ncheck exit = {code} (1 means DRIFT, as expected)")
assert code == 1

print("\n-- 5. an agent adds a file nothing declared as touched --")
(DEMO / "helper.py").write_text(
    "def payload():\n    return 'hello witness'\n# stable\n", encoding="utf-8"
)
(DEMO / "surprise.txt").write_text("out of scope\n", encoding="utf-8")
code = run("check")
print(f"\ncheck exit = {code} (3 means UNVERIFIED, not clean)")
assert code == 3

(DEMO / "surprise.txt").unlink()
shutil.rmtree(DEMO / ".witness", ignore_errors=True)
elapsed = time.perf_counter() - t0
print(f"\n== demo complete in {elapsed:.2f}s (no network, no install) ==")
PY