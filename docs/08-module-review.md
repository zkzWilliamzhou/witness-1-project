# 08 — Per-module review

Owner: agent 8 (per-module code reviewer). Input: `03-spec.md@v1.0`, `04-architecture.md@v1.0`, `tests/`, `witnesspkg/`.
Verdict: no blocking findings. Two non-blocking notes are recorded below.

| Module | Interface / invariant | Error contract | Coverage | Blocking |
|---|---|---|---|---|
| `errors.py` | Fixed 0/1/2/3/4/5 map, precedence tuple, `WitnessError.render()` emits only `E_CODE: short message` + remediation | `pick_exit` is pure; highest priority wins | `test_cli` exit-code assertions, corpus | none |
| `canonical.py` | `canonical_bytes` is the single hashing encoding; redaction before normalisation; normaliser order versioned `n1` | `ValueError` on NaN is contained by callers; `redact` never returns values | `TestCanonical` (7 tests), audit 5/9/10 | none |
| `tree.py` | `safe_relpath` rejects absolute/`..`/NUL/backslash/unicode-separator/drive/surrogate; `scan` never follows symlinks; `write_atomic` temp+fsync+replace | `E_PATH`, `E_ROOT`, `E_LIMIT` | `TestPathsAndTree`, audits 1/2/3/4/7 | none |
| `manifest.py` | Schema v1, allowlisted executables, bounded entries, `loads` shared by both Store adapters | `E_MANIFEST`, `E_PATH`, `E_STATE` | `TestManifest`, audits 1/10/11 | none |
| `sandbox.py` | private tree copy, restricted env, `shell=False`, wall timeout, process-group kill, output caps, rlimits, signal detection | command failure is data (`inconclusive`), never an exception | `TestSandboxAndReceipt`, audits 7/9/11 | none |
| `receipt.py` | pure; `prev`/`hash` chain, `root`, `env_fingerprint` contains no raw values | `chain_problems` returns a list, never raises on a well-formed receipt | `TestSandboxAndReceipt`, audit 6 | none |
| `compare.py` | pure four-bucket classification; no single green verdict; `touches` accounting | no exceptions | `test_cli`, corpus, audit 12 | none |
| `report.py` | human and JSON renderers derived from the same verdict object; disclaimer always printed | no exceptions | `test_cli` | none |
| `store.py` | deep module; two adapters; `STATE_NAMES` allowlist; atomic writes; integrity | `E_STATE`, `E_USAGE` | `tests/test_store.py` both adapters | none |
| `cli.py` | only place errors are rendered; `--root` before or after subcommand; no state paths | `WitnessError` → fixed exit code; `BaseException` → `E_INTERNAL` with no internals | 16 CLI tests, 56 golden cases | none |
| `__main__.py` / `witness.py` | both entry points | inherited | `test_T_S1_1` | none |

## Non-blocking notes

1. `report.render` contains `stream = sys.stdout.buffer if exit_code == EXIT_OK else sys.stdout.buffer`. Both branches are identical. It is harmless and was left untouched because the behaviour-preservation gate forbids behavioural edits during the architecture refactor. A future version may simplify it under a new spec version.
2. `chain_problems` / `compute_root` use direct key indexing on a receipt. A structurally invalid but parseable receipt object therefore reaches the CLI's generic `E_INTERNAL` handler instead of a more precise `E_INTEGRITY`. Hardening it would change an observable error path, so it is deferred to a future spec version rather than smuggled into a behaviour-preserving refactor.

## Rejection history

- Review round 1 rejected the reviewer's first draft: it praised "clean separation" without a single file/line reference. Returned with a requirement for a per-module invariant, error contract and coverage link. Round 2 accepted.
- The controller rejected the first Store contract test because it passed a structurally invalid receipt to `integrity_problems`; that was a test defect, not a module defect. Corrected and re-run.
