# Execution plan v1.0

Input: `03-spec.md@v1.0`, `04-architecture.md@v1.0`. Controller: boss. Ledger: `LEDGER.md`.

| Stage | Gate artifact | Gate condition | Rollback |
|---|---|---|---|
| P0 Skills installed | `skills/` (15 SKILL.md) | Each file non-empty and readable | Re-fetch from codeload |
| P1 Idea qualification | `01-research.md`, `02-product-contract.md` | Novelty boundary explicit; success metric falsifiable | Narrow the claim, new version |
| P2 Spec freeze | `03-spec.md@frozen` | Every item traces to a test ID | Reopen spec, no code |
| P3 Architecture freeze | `04-architecture.md@frozen`, ADRs | Interfaces, ownership, deletion test recorded | Return to P3 |
| P4 Red-green build | `tests/`, red log, green log | Red recorded before implementation; all green after | Reject module, reset that module |
| P5 Per-module review | `08-module-review.md` | No blocking items | Reassign defects |
| P6 Integration | `witness.py`, `scripts/demo.sh` | 30-second offline unattended demo | Revert integration patch |
| P7 Audit campaign | `docs/audit/round-1..8/` | Each round's executable check completed, decision.json written | Fix highest-severity confirmed defect, rerun dependent rounds |
| P8 Pre-refactor preservation | `docs/evidence/golden-pre.json`, `checksums-pre.sha256` | All contract tests pass, oracle locked | Do not enter P9 |
| P9 Refactor | `docs/09-refactor.md`, `store.py` v2 | Deletion test passed, two adapters exist | Restore pre-refactor baseline |
| P10 Post-refactor preservation | `golden-post.json`, diff | Byte-identical oracles, same exit codes and file effects | Revert refactor patch set |
| P11 Final verification | `docs/RELEASE.md`, `REPRODUCE.sh` | 9-step release sequence green | Do not publish; record blockers |

## 8 audit rounds (distinct focus, executable probe each)

1. Path traversal — `..`, absolute, NUL, duplicate slashes, Windows drive, backslash separators, unicode separators.
2. Symlink escape — symlinks inside/outside root, nested, target swap; `lstat` never `stat`.
3. TOCTOU — check-then-use races on state file replacement and symlink swap.
4. Partial writes — kill/fault at write fractions; atomic replacement, temp cleanup, no half-written state.
5. Unicode & binary — overlong UTF-8, invalid bytes, RTL override, NUL in names, binary fixtures, huge input.
6. Hash-chain integrity — flip byte, reorder entry, replace file, alter metadata; verify same canonical encoding before/after refactor.
7. Resource exhaustion — timeouts, output caps, file count, recursion, deep nesting, cleanup.
8. Error-path leakage, exit-code contract, cross-platform — every error path, no internal paths/secrets/tracebacks, full exit-code map, POSIX + Windows-like sandbox.

## Final release sequence (verifier, in order)

1. Print environment lock and artifact digests.
2. `python -m compileall` across the source tree.
3. Full test suite (`python -m unittest discover -s tests -v`).
4. Replay all eight audit decisions.
5. Run 30-second deterministic demo, timed with `perf_counter`.
6. Compare pre/post-refactor behavioural oracles.
7. Build docs from current evidence.
8. Verify no third-party import and no network call (`scripts/check_deps.py`).
9. Emit signed `docs/RELEASE.md` manifest.

## Controller rulings log

See `LEDGER.md`. Rulings are made without pausing the plan.
