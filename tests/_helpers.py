"""Shared deterministic test fixtures. Standard library only."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

README = """\
# demo

```bash witness
python echo.py
```
"""

ECHO = """\
from helper import payload
print(payload())
"""

HELPER = """\
def payload():
    return "hello witness"
# stable
"""

NOTE = "an untouched file\n"


def make_repo(root: str, helper: str | None = None, echo: str | None = None) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    Path(root, "README.md").write_text(README, encoding="utf-8")
    Path(root, "echo.py").write_text(echo or ECHO, encoding="utf-8")
    Path(root, "helper.py").write_text(HELPER if helper is None else helper, encoding="utf-8")
    Path(root, "note.txt").write_text(NOTE, encoding="utf-8")


def reset_state(root: str) -> None:
    shutil.rmtree(os.path.join(root, ".witness"), ignore_errors=True)


def cli(root: str, *args: str) -> tuple[int, bytes, bytes]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PROJECT)
    env.pop("PYTHONWARNINGS", None)
    proc = subprocess.run(
        [sys.executable, "-m", "witnesspkg", "--root", root, *args],
        cwd=str(PROJECT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


def cli_raw(*args: str) -> tuple[int, bytes, bytes]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PROJECT)
    proc = subprocess.run(
        [sys.executable, "-m", "witnesspkg", *args],
        cwd=str(PROJECT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    return proc.returncode, proc.stdout, proc.stderr


def repo() -> str:
    return tempfile.mkdtemp(prefix="witness-test-")


def state_path(root: str, name: str) -> str:
    return os.path.join(root, ".witness", name)
