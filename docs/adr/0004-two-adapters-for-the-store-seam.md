# ADR-0004 - Two adapters for the Store seam

Status: accepted. Date: 2026-11-10. Applies at P9 (post-audit refactor).

Decision: the deepened `Store` module has exactly two concrete adapters: `DiskStore` (production) and `MemoryStore` (contract tests). No registry, factory, plugin loader or compatibility shim is added. No new interface is created for mocking alone.

Why: "one adapter = hypothetical seam, two = real". `MemoryStore` is a required boundary for the behaviour-preservation oracle and for tests of tamper detection, not a convenience. Anything beyond two adapters would be speculative generality and would widen the public interface.

Deletion test (recorded before the refactor): deleting the v1 `store.py` makes path construction, atomic write, schema check and integrity logic reappear across four callers in `cli.py`. Complexity does not vanish; it reappears. The module is earning its keep and is a valid deepening target.

Consequence: the refactor must preserve all observable behaviour. `docs/09-refactor.md` records the pre/post golden oracles. Any byte difference reverts the refactor.

Revisit if: a third genuinely necessary concrete store appears. That requires a new ADR and a new spec version.
