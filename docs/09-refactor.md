# 09 — improve-codebase-architecture refactor record

Status: ACCEPTED. Behaviour preserved byte-for-byte.
Method: `skills/improve-codebase-architecture/SKILL.md` plus `skills/codebase-design` vocabulary. ADR-0004.

## Vocabulary

Module, interface, depth, seam, adapter, leverage, locality. See `GLOSSARY.md`.

## The friction actually observed in v1

`cli.py` constructed `.witness/<name>` paths in eight places, called `read_json` / `write_json` directly in four commands, and repeated `isinstance(..., dict)` checks. `store.py` was shallow: its interface (`read_json`, `write_json`) was nearly as complex as its two-line implementation. A change to the state layout would require editing `init`, `lock`, `check`, `verify` and `report` separately. Poor locality.

## Deletion test (recorded BEFORE the refactor in `04-architecture.md`)

Delete `store.py` → path construction, atomic write, schema checking and integrity logic reappear unchanged across four callers in `cli.py`. Complexity does not vanish; it reappears. The module is earning its keep, so it is a valid **deepening** target, not an inlining target.

## The seam and its two adapters

One adapter means a hypothetical seam; two means a real one.

- `DiskStore` — production. Atomic temp + `fsync` + `os.replace` + directory fsync.
- `MemoryStore` — required boundary for the Store contract tests and the behaviour-preservation oracle. It implements the same interface and the same error taxonomy. It is not a mock created only to satisfy a test runner: `tests/test_store.py` runs the full contract suite against both adapters.

No registry, factory, plugin loader, compatibility shim or third adapter was added. That would be speculative generality and would widen the public interface.

## What the deepened Store owns now

`.witness/` layout, path containment (`STATE_NAMES` allowlist), atomic writes, manifest loading and validation, receipt/tree/report deserialisation, and receipt chain integrity. Callers use a small interface:

```
store = make_store(root)
store.manifest() / store.receipt() / store.tree() / store.report()
store.read(name) / store.write(name, obj)
store.integrity_problems(receipt)
store.path(name)
```

`cli.py` no longer constructs a state path, opens a state file, or chooses an encoding. `diff` uses `store.read_receipt_file(path)` for receipts outside the root. The public CLI surface, error messages, exit codes, stdout/stderr bytes and state file bytes are unchanged.

## Behaviour-preservation proof (S9)

The verifier captured `docs/evidence/golden-pre.json` before the refactor and `docs/evidence/golden-post.json` after it, using `scripts/capture_golden.py` against a fixed fixture path.

| Item | Value |
|---|---|
| Golden cases | 56 (5 repository states x 10 commands, plus 6 error paths) |
| Captured per case | exit code, stdout bytes, stderr bytes, stdout/stderr length, sorted `.witness/` file digests and sizes |
| Pre SHA-256 | `88d4ac2e2955d5c499dd97195b48cbe5c30acf143176431a657e1aa4db864703` |
| Post SHA-256 | `88d4ac2e2955d5c499dd97195b48cbe5c30acf143176431a657e1aa4db864703` |
| Byte identical | **YES** |
| Exit-code distribution | `0: 36, 1: 8, 3: 4, 4: 5, 5: 3` |

No test was edited, skipped or added between the pre and post capture of the oracle (the Store contract tests were added before both captures). `docs/evidence/golden-diff.txt` records the comparison. Any byte difference would have reverted the refactor.

## Deleted pass-throughs

- `cli._state()` and `cli._ensure_state_dir()` — removed; `Store.path()` and `Store.write()` own them.
- `cli._read_receipt_arg()` — removed; `store.read_receipt_file()` owns it.
- Direct `read_json` / `write_json` imports in `cli.py` — removed for `.witness/` state.

`store.read_json` / `store.write_json` remain only as explicitly named v1 compatibility aliases; no CLI command uses them.

## Checklist (from `04-architecture.md`)

- [x] Friction identified from actual duplicated callers, not symmetry.
- [x] Durable rule named: the Store owns `.witness/` state.
- [x] Before/after interfaces drawn; every caller-visible obligation listed.
- [x] Deletion test recorded before the refactor.
- [x] Seam has exactly two concrete adapters.
- [x] Public interface reduced, not widened.
- [x] Orchestration, validation and integrity moved behind the seam.
- [x] Error semantics, ordering and side-effect placement preserved.
- [x] Dependencies explicit (`make_store`, no module-level singleton).
- [x] All changes inside the pre-approved Store/CLI boundary.
- [x] Contract test at the seam (`tests/test_store.py`) added before restructuring.
- [x] Pre-refactor golden suite green.
- [x] One reversible patch set; no behavioural edits bundled in.
- [x] Full matrix re-run; byte-identical outputs, exit codes and file effects.
- [x] Obsolete pass-throughs deleted.
- [x] Only architecture docs updated; user contract untouched.
- [x] Post-refactor verification record signed in `docs/RELEASE.md`.
