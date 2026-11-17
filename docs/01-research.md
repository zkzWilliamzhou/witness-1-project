# 01 — Research, prior art, and the novelty boundary

Owner: agent 1 (product & domain researcher), corrected by agent 9 (adversarial griller).
Status: accepted with corrections. Date: 2026-11-10.

## Method

Four specialist reports were produced: a prior-art scout, an independent ideator, an adversarial griller/fact-checker, and a workflow architect. The scout's claims were independently spot-checked. Full reports are archived in `/data/workspace/dr:*/result.md` (working artifacts, not part of this repo).

The ideator followed independent generation → clustering → criteria-before-scoring → bounded evidence check → reopened generation → adversarial review. The controller discarded its "4.35/5" score: no measurement, benchmark, user study, or confidence interval supported it. An ordinal preference is not evidence.

## What is actually out there (located evidence)

| Capability | Located tools | Where they stop |
|---|---|---|
| Declared change contracts / diff scope | Sembl (PyPI `sembl` 0.1.20; the scout's `sembl-dev/sembl` slug is **unverified**), MaruCheck, CodeVetter | Compare a diff to a contract; do not report which changed files were never exercised by any evidence |
| Per-turn undo / flight recorder | Turnal (`AadiJo/turnal`, Go, npm `@aadijo/turnal`), Turnback (`MFaizR77/turnback`, v0.9.1, MIT), Regent | Snapshot and restore; no behaviour-drift evidence bundle, no diff-coverage accounting |
| Hallucinated packages | `0xToxSec/slopcheck`, `microsoft/OSSGadget` (`oss-find-squats`), `rustfoundation/typomania` | Name existence and typosquats, not observable behaviour of a patched repo |
| Deterministic pre-call gates | Stroq, Prismor, Anthropic Sandbox Runtime (ambiguous slug) | Policy before the action; no reproducible before/after behaviour receipt |
| Provenance / BOM | in-toto, Sigstore/cosign, CycloneDX + cdxgen, Tellur, Whyline | Signing, BOM, attribution; not a per-command observable-output receipt |
| Golden / snapshot / contract testing | Jest snapshots, approval tests, Pact, differential and metamorphic testing | Assert current output against a stored expectation; no unverified-surface accounting, no environment-identity fail-closed gate, no hash chain, no auto-derived manifest |

The griller verified that MaruCheck, Stroq, Prismor, Turnback, Turnal, Regent, slopcheck, typomania and `oss-find-squats` all locate with directly supported claims. It flagged `Vericore` (a Bittensor fact-checking subnet, not an agent verifier), `logbook` (a Python logging library), `Lore` (Epic's VCS), and `Geiger` as generic collisions or unverified. `anthropics/sandbox-runtime` remained ambiguous. These corrections are applied here; the scout's report is downgraded from "repository inventory" to "market survey with fabrication risk".

## Kill decisions

Applied criterion: if a developer can get ~80% of the value by combining two mature tools and a short script, it is not a new program.

| Candidate | Verdict | Reason |
|---|---|---|
| Content-addressed causal action journal | WEAK | Git reflog + Turnal + hook script |
| Cross-agent deterministic action broker | WEAK | Stroq / Prismor already occupy it; a stdlib CLI cannot be a mandatory chokepoint |
| Cross-ecosystem semantic ghost-API verification | WEAK | Pact + property/OpenAPI conformance; also needs network, which violates offline |
| Interoperable change-contract verifier | WEAK | CycloneDX + Git + JSON Schema + jq |
| Granular AI-edit provenance / BOM | WEAK | Regent / Tellur + CycloneDX extension |
| "repoproto" workflow enforcer | KILL | Branch protection + CI + Markdown protocol |
| Assertion-churn detector | WEAK | Mutation testing + semantic diff + review |
| Behaviour-drift evidence emitter | **DEFENSIBLE, NARROW** | Survives only as an evidence emitter, not a safety oracle, and only if all 15 survival requirements are met |

## The 15 survival requirements (accepted verbatim as binding)

1. Manifest declares commands, inputs, allowed artifacts, env vars, fs scope, network policy, timeouts, post-conditions; absent declaration → refusal.
2. Both runs execute in an environment whose pins are hashed and reported; unmet identity → fail closed.
3. Every output class (stdout, stderr, exit, files, sockets, declared network) has an explicit `exact` / `normalized` / `ignore` policy; normalisation rules versioned and visible.
4. Structured golden outputs, metamorphic relations, user-defined equivalence predicates; text diff alone insufficient.
5. Report distinguishes observed drift, ignored fields, unknown fields, inconclusive runs; no single "all green" status.
6. Secrets, out-of-scope files, network payloads never in default reports; redaction policy and allowlist independently testable.
7. Runs reproducible from the artifact alone: manifest, environment identity, tool version.
8. Public evaluation set with benign non-semantic changes, real regressions, flaky outputs, env mismatch, deliberately incomplete manifests.
9. Measure false-positive drift, missed drift, setup time, maintenance burden vs `git diff` + existing tests.
10. Fail when an observed side effect is outside declared capture scope.
11. README disclaims proof of correctness, security, compliance, production readiness.
12. Machine-readable reports separate from human summaries; every finding cites command, artifact hash, env contract, normalisation rule.
13. Cross-platform demonstrated or supported platforms explicit and tested.
14. Local-only, no accounts or telemetry by default, documented retention/export controls.
15. Bypass test: an agent modification outside declared commands / side-effect scope reported as unverified, not "no drift".

Requirement 4 is only partially met: `witness` supports structured per-class policies and versioned normalisers, but does not implement arbitrary user-defined equivalence predicates or metamorphic relations. This is a **documented, release-known limitation**, not a hidden gap. Requirement 9 is measured on the shipped evaluation corpus, not on public pull requests; that is also documented.

## Honest novelty statement

No bounded search can establish that a function "does not exist in the world". The defensible claim is narrower: **no located mature, popular, standalone OSS tool combines auto-derived command manifests, pinned environment identity with fail-closed comparison, hash-chained reproducible receipts, and explicit diff-coverage accounting in one offline, stdlib-only CLI.** Every individual primitive has predecessors. If someone can reproduce 80% of `witness` with two mature tools and a short script, that falsifies the product claim and the project should be stopped.

## Distribution reality

105,000 GitHub stars is not an engineering target. Controllable: short name, one-command/no-install usage, 30-second demo, zero required config, MIT license, deterministic behaviour, honest README, low maintenance burden. Uncontrollable: timing, network effects, platform shifts, media exposure, competing defaults. The griller's proposed falsifiable substitute is adopted: on the shipped corpus, count behaviour regressions found that a plain `git diff` + the project's own tests would have accepted, with reproducibility and false-positive counts. See `docs/evidence/evaluation.md`.
