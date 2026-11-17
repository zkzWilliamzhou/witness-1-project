# 04 — Architecture v1.0 (frozen before implementation)

Owner: agent 3. Input: `03-spec.md@v1.0`. Status: frozen.

## Domain vocabulary
See `GLOSSARY.md`. Architecture vocabulary: module, interface, depth, seam, adapter, leverage, locality.

## Module topology (v1)

```
witnesspkg/
  __main__.py   CLI adapter: argv parsing, dispatch, exit-code mapping
  cli.py        command implementations (init/lock/check/verify/diff/report/version)
  errors.py     WitnessError taxonomy, stable E_* codes, exit-code map
  canonical.py  redaction, normalisers, canonical JSON, sha256
  tree.py       tree scan, digest, diff, symlink handling
  manifest.py   schema validation, init derivation, ast import graph
  sandbox.py    hermetic copy, restricted env, subprocess, limits, capture
  receipt.py    entry construction, hash chain, verify
  compare.py    entry/overall classification, unverified accounting
  report.py     human + JSON renderers
  store.py      v1: thin read_json/write_json wrappers  <-- REFACTOR TARGET
```

## Interfaces (caller-visible obligations)

- `canonical.canonical_bytes(obj) -> bytes` — deterministic, used by every hash.
- `tree.scan(root) -> TreeSnapshot` — sorted, excludes `.witness/`, `.git/`, symlinks never followed.
- `manifest.load(path, root) -> Manifest` — validates S3; raises `WitnessError(E_PATH|E_MANIFEST|E_STATE)`.
- `sandbox.run(entry, root, tree) -> Observation` — never raises on command failure; returns `status`.
- `receipt.build(observations, manifest, tree, env) -> Receipt` — pure.
- `compare.classify(receipt, current_observations, current_tree, locked_tree) -> Verdict` — pure.
- `report.render(verdict, as_json) -> (bytes, exit_code)` — pure; same object for both formats.
- `store.read_json / write_json` — v1 thin wrappers.

## Data ownership

| Data | Owner | Others may |
|---|---|---|
| Manifest schema | `manifest.py` | read only |
| Tree snapshot/diff | `tree.py` | read only |
| Normaliser order + redaction rules | `canonical.py` | call, never reimplement |
| Hash chain | `receipt.py` | `verify` only |
| Exit-code map | `errors.py` | `cli.py` maps, nobody else |
| File paths under `.witness/` | `cli.py` (v1) → `store.py` (v2 refactor) | nobody else |

## Error paths

All modules raise `WitnessError` with a stable code. `cli.py` is the only place that catches it and renders. Subprocess failures are data (`status: inconclusive`), not exceptions.

## Safe defaults

`network: deny` required or declared `allow`; restricted env; no shell; timeout mandatory; output cap mandatory; atomic writes; path containment; redaction before hashing; `.witness/` excluded from the tree.

## Dependency graph (no cycles)

```
cli -> {manifest, tree, sandbox, receipt, compare, report, store, errors}
sandbox -> {canonical, tree, errors}
receipt -> {canonical, errors}
compare -> {canonical, tree, errors}
report -> {errors, canonical}
manifest -> {canonical, errors, tree}
tree -> {canonical, errors}
store -> {canonical, errors}
```

## Named deepening target (for the post-audit refactor)

**v1 friction:** `read_json`, `write_json`, path construction for `.witness/*`, atomic replacement, schema-version checks, and integrity checks are spread across `cli.py` with duplicated `try/except` and `os.replace` logic in four commands. A change to the state format requires editing four callers (poor locality). The `store` module is shallow: its interface is nearly as complex as its implementation, and deleting it would barely move complexity.

**Deletion test (recorded before refactor):** delete `store.py` → all path/atomic-write/schema logic reappears unchanged across `init`, `lock`, `check` and `verify` (four callers). Complexity does not vanish; it reappears. → the module is earning its keep and is a valid deepening target.

**Seam:** `Store` interface with two concrete adapters — `DiskStore` (production) and `MemoryStore` (contract tests, required boundary). Two adapters → real seam, not hypothetical.

**Depth after refactor:** `Store` owns `.witness/` layout, path containment, atomic writes, schema validation, and receipt integrity. Callers call `store.lock_manifest()`, `store.read_receipt()`, `store.write_receipt()`, `store.read_tree()`, `store.write_tree()` through a small interface. No caller constructs a `.witness/` path or opens a state file.

**Constraint:** S9 behaviour preservation. Captured before and after with a byte-identical golden corpus. Zero caller-visible behaviour changes are permitted. See `docs/09-refactor.md`.

## ADRs

- `docs/adr/0001-offline-stdlib-only.md`
- `docs/adr/0002-no-single-green-verdict.md`
- `docs/adr/0003-best-effort-network-deny.md`
- `docs/adr/0004-two-adapters-for-the-store-seam.md`
