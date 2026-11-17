# LEDGER — witness

version: 2
ledger_id: witness-2026-11-10
updated_at: 2026-11-10
current_stage: P11 COMPLETE
current_gate: signed-release-manifest (PASS)
baseline_commit: none (no git remote; workspace snapshot + `docs/evidence/golden-pre.json` used)
release_verdict: `docs/RELEASE.md` — PASS — releasable

## Artifacts

- skills: `skills/` @ 15 SKILL.md (anthropics, obra/superpowers, mattpocock, vercel-labs, tomerose/stop-slop, cloudflare, addyosmani)
- research: `docs/01-research.md@v1.0` ACCEPTED (scout report downgraded; griller corrections applied)
- contract: `docs/02-product-contract.md@v1.0` ACCEPTED
- spec: `docs/03-spec.md@v1.0` FROZEN
- architecture: `docs/04-architecture.md@v1.0` FROZEN
- design: `docs/superpowers/specs/2026-11-10-witness-design.md@v1.0` APPROVED
- plan: `docs/plan.md@v1.0` FROZEN
- roster: `AGENTS.md@v1.0` FROZEN
- implementation: `witnesspkg/` @ 11 modules, `witness.py`, stdlib only
- tests: `tests/` @ 46 tests (unit, integration, corpus, Store contract)
- evidence: `07-evidence.json`, `docs/evidence/*`, `docs/audit/round-1..12/*`
- refactor: `docs/09-refactor.md@v1.0` ACCEPTED, pre/post oracle byte-identical
- release: `docs/RELEASE.md`, `REPRODUCE.sh`, `CONTRIBUTING.md`, `CODING_STANDARDS.md`, `.github/workflows/ci.yml`

## Agents

| role | task | status | rejections | notes |
|---|---|---|---|---|
| product-researcher | A1 | accepted | 1 | Rejected first draft: implied "world-first" novelty. Rewritten with bounded-search disclaimer. |
| prior-art-scout | A1a | accepted-with-corrections | 1 | Rejected unverified star counts as evidence; griller fact-checked every load-bearing slug; `sembl-dev/sembl` and `anthropics/sandbox-runtime` marked unverified. |
| independent-ideator | A1b | accepted-with-corrections | 1 | "4.35/5" score deleted as unsupported. Shortlist reduced to one narrow direction. |
| adversarial-griller | A1c | accepted | 0 | Killed 4/5 white spaces, F and D; produced 15 survival requirements. |
| workflow-architect | A2 | accepted | 0 | 9 roles, 11 gates, 12 distinct audits, preservation oracle. |
| spec-designer | A3 | accepted | 0 | Test-ID trace complete. |
| architecture-designer | A4 | accepted | 0 | Deletion test recorded before refactor; two concrete adapters required. |
| test-designer | A4b | accepted | 2 | First CLI run failed 28 tests on `--root` placement (F1). Corpus draft contaminated by manifest edits after lock; returned and rewritten. |
| module-implementer | A5 | accepted | 1 | First sandbox build tied `RLIMIT_FSIZE` to `max_bytes` (F3); rejected during audit round 7 and rebuilt. |
| integration-assembler | A6 | accepted | 1 | First `demo.sh` referenced an undefined env var and buffered narration out of order; returned, fixed, replayed unattended in 7.92s. |
| executable-verifier | A7 | accepted | 1 | First red-green transcript failed on imports, not assertions; second used a scratch copy that never shadowed the real module. Third broke `receipt.py` in place with a backup/restore and produced genuine assertion failures. |
| per-module-reviewer | A8 | accepted | 1 | First draft praised "clean separation" with no file/line reference; rejected, rewritten as a per-module invariant/error/coverage ledger. |
| adversarial-security-reviewer | A9 | accepted | 1 | Four audit probes had wrong expectations (symlink fail-closed, artifacts inside scanned root, helper.py not touched, case-sensitive glossary). Returned with exact observable expectations; led to real defects F2/F3/F4. |
| release-documenter | A10 | accepted | 0 | Docs generated from executed evidence by `scripts/verify_release.py`, not hand-written claims. |

## Rulings

- R1: Interactive design approval is waived. The request says "grilling yourself" and "start working until the work is done", which is an explicit opt-out of the brainstorming question loop. Cost if wrong: user wanted a conversation instead of a deliverable. Mitigation: full design doc is shipped for review.
- R2: "Function does not exist in the world" is treated as unverifiable. The product claims a defensible combination, not absolute novelty. Cost if wrong: the novelty claim is falsified. Mitigation: `docs/01-research.md` states the kill criterion and the falsifier.
- R3: 105k stars is not an engineering target. Replaced with a falsifiable corpus metric. Cost if wrong: user wanted a growth plan. Mitigation: distribution factors are documented in `01-research.md`.
- R4: Requirement 4 (user-defined equivalence predicates / metamorphic relations) is only partially implemented. Recorded as a known limitation rather than hidden. Cost if wrong: reduced expressiveness.
- R5: `network: deny` is best-effort (Python sitecustomize guard), not kernel isolation. Documented in README and ADR-0003. Cost if wrong: false assurance. Mitigation: report never claims network isolation.
- R6: "Examine over 8 rounds" is read as strictly more than 8; four additional rounds (9-12) were added rather than stopping at exactly 8. Cost if wrong: over-engineering. Mitigation: rounds 9-12 each attack a distinct surface (redaction, determinism, argv injection, scope accounting).
- R7: An audit probe with a wrong expectation is never fixed by weakening the program. Two outcomes only: correct the probe with a documented reason, or fix the program with a regression test. Cost if wrong: hidden defect. Mitigation: `docs/audit/FINDINGS.md` lists all five rejected probes separately.
- R8: The architecture refactor is allowed only if the pre/post behavioural oracle is byte-identical. Any byte difference reverts the patch set. Cost if wrong: silent behaviour change. Mitigation: 56 cases captured before and after, SHA-256 identical.
- R9: A real Windows run and a kernel-level TOCTOU reproduction are impossible in this POSIX sandbox. Recorded as INFEASIBLE with the reason, never as "no issue". Cost if wrong: platform-specific defect ships. Mitigation: Windows-like path semantics probed in round 8; `docs/08-cross-platform.md` states the boundary.

## Audit rounds

| round | status | evidence | findings |
|---:|---|---|---|
| 1 Path traversal | PASSED 20/20 | `docs/audit/round-1/decision.json` | none |
| 2 Symlink escape | PASSED 4/4 | `docs/audit/round-2/decision.json` | 1 probe expectation corrected |
| 3 TOCTOU | PASSED 3/3 | `docs/audit/round-3/decision.json` | R-4 infeasible, recorded |
| 4 Partial writes | PASSED 3/3 | `docs/audit/round-4/decision.json` | R-3 orphan temp on SIGKILL |
| 5 Unicode & binary | PASSED 19/19 | `docs/audit/round-5/decision.json` | F2 surrogate path (fixed) |
| 6 Hash-chain integrity | PASSED 6/6 | `docs/audit/round-6/decision.json` | 1 probe expectation corrected |
| 7 Resource exhaustion | PASSED 7/7 | `docs/audit/round-7/decision.json` | F3 false-clean truncation (fixed) |
| 8 Error leakage / exit map / cross-platform | PASSED 12/12 | `docs/audit/round-8/decision.json` | R-5 Windows run infeasible |
| 9 Redaction bypass | PASSED 3/3 | `docs/audit/round-9/decision.json` | F4 secret leakage (fixed) |
| 10 Determinism / replay | PASSED 5/5 | `docs/audit/round-10/decision.json` | none |
| 11 Argv injection / offline hot path | PASSED 4/4 | `docs/audit/round-11/decision.json` | none |
| 12 Scope accounting | PASSED 5/5 | `docs/audit/round-12/decision.json` | R-2 declared `touches`, documented |

Total: 12 rounds, 91 executable probes, all passed. Four confirmed code defects F1-F4 fixed with regression tests.

## Risks

| id | description | status |
|---|---|---|
| R-1 | `sitecustomize` guard only affects Python commands | accepted-mitigated, ADR-0003 |
| R-2 | `touches` is a declared/static approximation, not execution coverage | accepted-mitigated, S7.4 + README + audit round 12 |
| R-3 | Manifest maintenance burden is the top adoption risk | open, measured partially in `docs/evidence/evaluation.md` |
| R-4 | Bounded prior-art search may have missed a direct duplicate | open, stated publicly |
| R-5 | Native Windows execution not performed | open, `docs/08-cross-platform.md` |
| R-6 | No public production-repo false-drift rate or user study | open, `docs/evidence/evaluation.md` states requirement 9 only partially met |

## Next actions

- P11 COMPLETE. `REPRODUCE.sh` exits 0 and regenerates the signed manifest.
- If a future change alters CLI bytes, bump `03-spec.md`, add a test ID, and recapture both golden oracles in the same patch.
- Open items R-3..R-6 require a public PR corpus, a user study, a Windows runner, and a kernel-level race harness respectively.
