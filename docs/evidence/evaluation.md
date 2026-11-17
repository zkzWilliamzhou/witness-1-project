# Evaluation — shipped corpus

Requirement 9 from the adversarial griller. This is a falsifiable quality target, not a star count. Raw per-case results: `corpus-results.json`. Re-run with `python -m unittest discover -s tests` (the corpus test rewrites that file).

## Corpus

12 cases, all executable and offline, in `tests/test_corpus.py`:

| Case | Kind | Expected exit |
|---|---|---:|
| baseline | clean | 0 |
| benign-comment | benign | 0 |
| benign-whitespace | benign | 0 |
| real-stdout-drift | real regression | 1 |
| real-stderr-drift | real regression | 1 |
| real-exit-drift | real regression | 1 |
| real-file-output-drift | real regression | 1 |
| flaky-timeout | flaky | 2 |
| env-mismatch | environment | 2 |
| incomplete-manifest | incomplete | 3 |
| missing-touched-file | incomplete | 2 |
| deleted-entry | incomplete | 2 |

`benign` changes are supposed to produce zero drift. `real` changes are observable regressions that a plain `git diff` plus the project's own tests would not necessarily flag (no test asserts the CLI output string). `flaky`, `env` and `incomplete` cases must fail closed rather than return clean.

## Measured results

| Metric | Value |
|---|---|
| Total cases | 12 |
| False-positive drift on benign changes | 0 |
| Missed real regressions | 0 |
| Inconclusive cases | 4 |
| Unverified-only cases | 1 |
| Clean cases | 3 |
| Receipt reproducibility | byte-identical, verified in audit round 10 |
| Setup | `init` + `lock`, zero configuration, offline |
| Manifest maintenance | 1 derived entry from one tagged README fence; `touches` derived by `ast` |

## What this measurement does and does not show

It shows that, on this corpus, the tool separates benign edits from observable regressions, fails closed on environment/flakiness, and reports out-of-scope changes. It does **not** show a low false-drift rate on public production repositories, a measured reviewer time-to-find improvement, or a maintenance-cost comparison on real teams. Those require a public PR corpus and a user study. Requirement 9 is therefore only partially met, and that is stated rather than hidden.

Requirement 4 (user-defined equivalence predicates and metamorphic relations) is also only partially met: the shipped equivalence language is `exact` / `normalized` / `ignore` plus six versioned normalisers. No arbitrary predicates. README states it.

## Known limitations carried into the release

- R-2: `touches` is a declaration / static import graph, not measured execution coverage.
- R-1: `network: deny` is best-effort for Python children, not kernel isolation.
- R-5: real Windows run not performed.
- No arbitrary equivalence predicates.
