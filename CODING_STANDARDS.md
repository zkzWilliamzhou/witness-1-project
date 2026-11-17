# Coding standards

Enforced by `scripts/check_deps.py`, `tests/test_cli.py::test_T_S1_2_no_third_party_import`, and the release gate.

## Hard constraints

| Rule | Check |
|---|---|
| Python 3.10+, standard library only | `check_deps.py` AST scan |
| No runtime network imports (`socket`, `urllib`, `http`, `requests`, ...) | `check_deps.py` |
| No dynamic code execution of repository content | `subprocess` with `shell=False`, argv as a list |
| No `eval` / `exec` on untrusted input | manual review; manifest parsing uses `json.loads` only |
| Canonical JSON encoding for every hash | `witnesspkg.canonical.canonical_bytes` |
| Errors never expose internals | `WitnessError.render()` is the only error printer |
| Atomic state writes | `witnesspkg.tree.write_atomic`; `Store.write` |

## Style

- `from __future__ import annotations` in every module; type hints on public functions.
- Modules are deep: a small interface over real behaviour. No pass-through wrappers, no compatibility shims for interfaces that have one caller.
- Pure functions live in `canonical.py`, `receipt.py`, `compare.py`. I/O lives in `tree.py`, `sandbox.py`, `store.py`. `cli.py` only parses, dispatches and renders errors.
- Constants at module scope, uppercase. No magic numbers inside conditionals without a named constant (`MAX_FILES`, `_FS_LIMIT`, `EXIT_*`).
- Prefer `dataclass` or explicit typed constructors over untyped dicts at module boundaries.
- Comments explain *why*, never restate the line above.
- No `TODO`, `FIXME`, `HACK` in shipped source. Deferred work belongs in `docs/08-module-review.md` or an ADR with a reason.
- Deterministic output: no timestamps, PIDs, hostnames, absolute paths, or unordered iteration in receipts.
- `sort_keys=True`, compact separators and UTF-8 for all state files.

## Error contract

Fixed exit codes: `0` clean, `1` drift, `2` inconclusive, `3` unverified-only, `4` integrity, `5` usage/config. Precedence `5 > 4 > 2 > 1 > 3 > 0`. Every `WitnessError` subclass renders `E_CODE: short message` plus one remediation line. Catch `BaseException` only at the CLI boundary, and never include exception text.

## Test conventions

- Test names carry their spec ID: `test_T_S5_2_high_entropy`.
- Every test is offline, seed-stable, and uses a fresh temp repo.
- Contract tests run against BOTH Store adapters (`tests/test_store.py`).
- Security findings need an executable probe; each audit round ships `commands.log`, `observations.json`, `decision.json`.
- Red before green: `scripts/red_green.py` is the recorded pattern (`docs/evidence/red-green.log`).

## Review checklist

1. Does the change alter CLI stdout/stderr bytes, exit codes, or state file bytes? If yes, the golden oracle must change in the same PR with a spec version bump.
2. Does every new branch have a test ID and a negative case?
3. Does any new path construction bypass `safe_relpath` / `Store.path`?
4. Does any new output channel bypass redaction?
5. Are limitations documented rather than smoothed over?
