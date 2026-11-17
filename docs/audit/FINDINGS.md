# Audit findings and fix log

Twelve rounds, 91 executable probes. Full evidence in `round-N/`. This file records what was actually found, what was fixed, and what was deliberately left as a documented limitation. The controller rejected four audit probes whose expectations were wrong; those are listed separately so nobody mistakes a bad test for a clean program.

## Confirmed code defects and fixes

| ID | Round | Severity | Finding | Fix | Regression test |
|---|---|---:|---|---|---|
| F1 | pre-audit (first green attempt) | Important | `--root` was declared only on subparsers, so `witness --root X check` failed with argparse exit 2. All 28 CLI tests failed. | Top-level `--root` plus `sub_root` on subparsers; subcommand value wins. `main()` resolves precedence. | `test_cli.TestEndToEnd` (all 16 CLI tests) |
| F2 | 5 | Important | `safe_relpath` accepted surrogate code points produced by `surrogateescape`. On POSIX those round-trip into raw filesystem bytes; on Windows they are ambiguous. | Reject any `U+D800..U+DFFF` code point with `E_PATH`. | `test_T_S3_4_rejects_traversal_and_absolute` extended with `\udcff\udcfe` |
| F3 | 7 | Critical | `RLIMIT_FSIZE` was tied to `entry.max_bytes`. A child writing more than the cap got `SIGXFSZ`, produced a short stdout, and `witness` recorded `status: ok` with an empty reason. An incomplete run looked complete. | `RLIMIT_FSIZE` is now a fixed 64 MiB, independent of the output cap, so `read(cap+1)` can observe truncation. Any negative returncode (signal kill) is `inconclusive` with `reason: signal`. The rlimit loop was also deduplicated. | `test_T_S4_6_output_cap_is_inconclusive`, audit round 7 `output-cap-*` ladder |
| F4 | 9 | Important | High-entropy credentials split by a separator (spaces, dots) escaped redaction because the token regex required 32 contiguous base64-ish characters. | Token regex lowered to 20+ chars over `[A-Za-z0-9+/=_.-]`; entropy heuristic lowered to 20 chars / 8 distinct / 3.0 bits. Bare hex digests are explicitly excluded so hashing output is not hidden. | `test_T_S5_2_entropy_with_separator_and_hash_preserved`, audit round 9 `attack-secret-redaction` |

F3 is the most serious. It was a false-assurance bug of exactly the kind the adversarial griller warned about: the tool would have reported a clean run for a command the kernel had killed.

## Rejected audit probes (test defects, not code defects)

| Round | Bad expectation | Correction |
|---|---|---|
| 2 | Expected `lock` to succeed after a declared `touches` path was swapped for an escaping symlink. | The tool correctly fails closed with `E_PATH`. Probe now asserts exit 5 and no outside content. |
| 6 | Wrote tampered receipt copies INSIDE the scanned repo, then expected the intact `verify` to pass. | `scan(root)` legitimately saw the extra files and changed `tree_root`. Variant artifacts moved to an external temp dir. |
| 7 | Expected `RLIMIT_FSIZE` truncation to be reported as `output-truncated`. | Led directly to F3. Code fixed rather than the expectation. |
| 12 | Changed `helper.py` and expected it to be "touched". | The audit `echo.py` imports nothing, so `derive` touches only `echo.py`. Probe changed `echo.py` instead. |
| 12 | Case-sensitive glossary check for `touches`. | Lowercased the comparison. |

## Confirmed limitations (documented, not hidden)

| ID | Round | Limitation | Mitigation |
|---|---|---|---|
| R-1 | 8 / ADR-0003 | `network: deny` is a `sitecustomize` socket guard for Python children, not kernel isolation. Native binaries are not intercepted. | README, ADR-0003, and the report never claim full isolation. Audit round 11 runs the whole CLI under a socket-denying guard. |
| R-2 | 12 | `touches` is a declaration / static `ast` import graph, not measured execution coverage. A manifest declaring every path yields an empty `unverified` bucket. | README, `GLOSSARY.md`, ADR-0002, and the report's four-bucket output all state this. No `SAFE` verdict exists. |
| R-3 | 4 | `SIGKILL` mid-write can leave an orphan `.witness-tmp-*` file because no `finally` block runs. Committed state is never partial. | Recorded in `round-4/observations.json`; `write_atomic` uses temp+fsync+`os.replace`. |
| R-4 | 3 | A true kernel-level TOCTOU race could not be reproduced with stdlib-only primitives in this sandbox. | Recorded as INFEASIBLE, not "no issue". Deterministic symlink-replacement and 300-iteration concurrent swap harnesses pass. |
| R-5 | 8 | A real Windows run was not performed. | README and `docs/08-cross-platform.md` state POSIX-only verification. Windows path semantics are probed in round 8. |

## Optimisations made during the fix wave

- Deduplicated four nearly identical `resource.setrlimit` try/except blocks into one bounded loop (`sandbox._make_limits`).
- Made `RLIMIT_FSIZE` independent of `max_bytes`, removing a whole class of silent truncation.
- Consolidated redaction matching so known-shape rules fire before the entropy heuristic, and hex digests are excluded in one place.
- Moved variant/artifact files out of scanned repository roots in the audit harness, which also made the integrity probes meaningful.

## Controller verdict

All 12 rounds pass. 42 unit/integration/corpus tests pass. The three most dangerous behaviours (false-clean truncated runs, escaping symlink acceptance via surrogate paths, secret leakage) are fixed with regression tests. No audit round was accepted on prose alone; every `decision.json` is accompanied by `commands.log` and `observations.json`.
