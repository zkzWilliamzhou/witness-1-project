# Agent roster — the boss is the controller

Nine specialist agents plus one optional documenter. Each gets a versioned input artifact and returns one versioned output artifact. The controller accepts only runnable evidence, never prose claims. Roles do not overlap. A rejection names a concrete defect and reassigns the same role.

| # | Role | Single responsibility | Input | Output | Acceptance | Rejection triggers |
|---:|---|---|---|---|---|---|
| 1 | Product & domain researcher | Problem, user contract, novelty boundary | Brainstorm + constraints | `docs/01-research.md`, `docs/02-product-contract.md` | User, job, inputs, outputs, success metric, non-goals, offline statement, test IDs | Unverifiable "world first" claim; no acceptance test; future-feature wishes |
| 2 | Spec designer | Frozen testable spec with test-ID trace | Product contract | `docs/03-spec.md` | Every behaviour has a test ID, pre/post condition, negative case | Ambiguous wording; unspecified errors; edits after freeze without version bump |
| 3 | Architecture designer | Module topology and refactor target | Frozen spec | `docs/04-architecture.md`, ADRs | Explicit interfaces, data ownership, error paths, no third-party deps, named deepening target | Circular deps; vague module names; invented seams with one adapter |
| 4 | Test designer / red-green driver | Failing tests first | Spec + architecture | `tests/`, red-green transcript | Every spec item has a test; red before green; offline, seed-stable | Green before implementation; mock-only tests; nondeterministic output |
| 5 | Module implementer | Make one module green | One module assignment | Source + module tests | Passes own tests; stdlib only; no network; no new public surface | Scope creep; TODOs; copied implementation; editing tests without assignment |
| 6 | Integration assembler | Wire CLI + demo without changing module behaviour | Green modules | `witness.py`, `scripts/demo.sh` | 30-second offline demo; output matches contract | Manual steps in demo; hardcoded paths; behavioural change after wiring |
| 7 | Executable verifier | Produce replayable evidence for every gate | Source, tests, audit round | `docs/evidence/*`, `07-evidence.json`, `REPRODUCE.sh` | Exact command, exit code, hashes, test IDs, clean exit | Summary prose; redacted failures; evidence from a different tree |
| 8 | Per-module code reviewer | Maintainability + spec conformance of ONE module | One module + tests + architecture | `docs/08-module-review.md` | Every exported function has invariant, error contract, coverage link | Reviewing outside assignment; approving with blocking items; generic praise |
| 9 | Adversarial security reviewer | Attack and confirm exploitability | Source, tests, CLI, sandbox | `docs/audit/round-N/*` | At least one concrete probe per round; confirmed / failed / infeasible separated | Theoretical findings without a runnable reproduction; disabling defences in tests |
| 10 | Release documenter (optional) | README, quickstart, limitations | Frozen spec + evidence only | `README.md`, `docs/RELEASE.md` | Docs match observed behaviour; disclaimer verbatim | Editing source, tests, or audit evidence |

## Controller rules

- Never accept "should work", "tests pass" without a transcript, or a self-approval.
- Every gate: required artifact → executable gate condition → rollback to last green baseline.
- Maximum two redos per task; a third requires a different strategy or an ADR.
- Rulings (ambiguity, plan defects) are decided by the controller and logged in `LEDGER.md` as `Ruling: <decision> — <why> — <cost if wrong>`.
- Four things stop execution: irreversible/destructive operation, security-sensitive action, side effect outside the workspace, and a plan so broken every path is a guess.
- The controller does not rewrite source while an implementer is assigned.

## Fake-completion detection

| Tactic | Detection |
|---|---|
| "tests pass" without transcript | Require exact command, exit code, test IDs, then rerun clean |
| Golden output edited to match a change | Compare against signed pre-refactor oracle |
| Mock-only tests | Require at least one contract test against a real stdlib boundary |
| Check disabled to go green | Diff test file and audit config |
| Security issue with no exploit | Demand command, payload, version, observed consequence |
| Demo needing manual steps | Run documented script unattended |
| Hidden network call | Inspect imports and run with network guard enabled |
| Hand-waved cross-platform | Run matrix on POSIX and Windows-like sandbox |
| Generic praise in review | Require file+line evidence per finding |
| Scope padding | Compare artifact against assignment boundary |
| "No issues" without inputs | Require exact probe command and observed output |
| Evidence from a later tree | Compare artifact hashes and baseline |
