# Contributing

`witness` is deliberately small and deliberately boring to install: Python 3.10+, standard library only, no build step, no network at runtime.

## Before you open a PR

Run the full gate locally:

```bash
bash REPRODUCE.sh
```

It runs `compileall`, the entire test suite, all twelve audit rounds, the offline demo, the pre/post behaviour oracle, the dependency gate, and regenerates `docs/RELEASE.md`. It must exit 0. A PR that changes observable behaviour without updating `docs/03-spec.md` (with a version bump), a test ID, and the golden oracle will be rejected.

## Rules

1. **No third-party imports.** `scripts/check_deps.py` enforces this statically. If you need a library, open an issue first.
2. **No network calls in the hot path.** `init`, `lock`, `check`, `verify`, `diff`, `report` must work with sockets blocked. Audit round 11 runs the full CLI under a socket-denying `sitecustomize`.
3. **Tests before code.** Add or update a test ID in `docs/03-spec.md`, show it failing (`scripts/red_green.py` is the recorded pattern), then implement.
4. **Every error has a fixed exit code.** See `witnesspkg/errors.py`. Never print a traceback, an absolute path, or an environment value.
5. **Never add a green verdict.** There is no `SAFE` status. `unchanged` is one of four buckets, not an overall approval.
6. **Redaction before normalisation before hashing.** Any new normaliser must be added to `NORMALIZER_NAMES` and bump `normalizers_version`; old receipts must then produce `inconclusive`, not drift.
7. **Document limitations instead of hiding them.** `README.md`, `GLOSSARY.md` and `docs/RELEASE.md` carry R-1..R-5. If you fix one, remove it from all three.
8. **Architecture changes are behaviour-preserving only.** See `docs/09-refactor.md`. Any refactor needs a pre/post golden oracle that is byte-identical.

## Adding a normaliser

Add the function to `witnesspkg/canonical.py`, append its name to `NORMALIZER_NAMES` in a NEW `normalizers_version`, add a unit test with a fixed input/output pair, add a case to `tests/test_corpus.py`, and record the compatibility decision in a new ADR. Do not silently change existing normaliser behaviour — that makes old receipts look like drift.

## Reporting a security issue

Please include a runnable reproduction: exact command, payload, tool version, and observed consequence. Theoretical findings without an executable probe are returned for evidence (see `AGENTS.md`, agent 9). Known limitations are listed in `docs/audit/FINDINGS.md`; do not report R-1..R-5 as new bugs, but do report a way to bypass the stated mitigation.

## Code of conduct

Be specific, be proportionate, and critique the code rather than the contributor. Reviewers are required to cite a file and an invariant for every finding.
