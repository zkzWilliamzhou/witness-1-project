# Design — witness

Status: APPROVED BY CONTROLLER (interactive approval explicitly waived by the request: "grilling yourself ... start working until the work is done").
Date: 2026-11-10
Owner: controller (boss/manager)

## Intent and the why

AI coding agents now produce changes that pass the existing test suite, pass lint, and get a human rubber stamp, while quietly changing behaviour that users actually observe. The failure is not a broken test. It is a behaviour nobody wrote a test for.

`witness` answers one narrow question: **between two states of a repository, which externally observable outputs of the commands you declared changed, and which changed files were never exercised by those commands?**

The second half is the part existing tools do not do. Snapshot testing, golden files, Pact, Turnal, Turnback, Sembl, MaruCheck, Stroq and Prismor all record or gate *something* (see `docs/01-research.md`), but none of them reports, in the same artifact, "here is the drift AND here is the part of the diff your evidence does not cover". A single green verdict is the dangerous default. `witness` has no single green verdict.

## Goals

- One-command install (it is a single Python file plus a stdlib package; no pip dependency).
- A 30-second, offline, deterministic demo.
- A manifest that is cheap to maintain: `witness init` derives candidate commands and their `touches` sets from the repository itself (README fences and a static Python import graph).
- Reports that separate `unchanged`, `drift`, `inconclusive`, and `unverified`.
- Reproducible evidence: a receipt is verifiable from its own contents and the tree hash, with no network, no account, no telemetry.
- Deterministic canonicalisation with visible, versioned rules. A normaliser that hides evidence is worse than noise.
- Safe by default: restricted env, no shell, timeouts, output caps, rlimits where available, atomic writes, path and symlink containment, redaction of secrets.

## Non-goals

- Proving correctness, security, compliance, or production readiness.
- Proving or attributing human vs AI authorship.
- Judging code quality or maintainability.
- Blocking an agent at runtime, sandboxing arbitrary native binaries, or kernel-level network isolation.
- Replacing tests, review, or threat modelling.
- Being a framework, a plugin system, or a server.

## Anti-goals (would make this a failure even if it works)

- A single `PASS` / `SAFE` status. The tool must never imply that an unexercised change is verified.
- Silent normalisation. Every ignored field must be listed in the report.
- Writing raw environment values, secrets, or absolute paths into a receipt.
- Requiring the user to hand-maintain a large manifest.
- Any network call in the hot path, any third-party runtime dependency, any telemetry.

## Constraints

- Python 3.10+, standard library only.
- Offline. No network in the hot path.
- Deterministic: no timestamps, durations, PIDs or absolute paths in receipts.
- Cross-platform paths, no `shell=True`, no hardcoded `/tmp`.
- Manifest execution is opt-in and local. The user chooses the commands.

## Approaches considered

| # | Approach | Trade-off | Decision |
|---|---|---|---|
| 1 | Runtime action firewall / per-turn undo journal (Stroq, Prismor, Turnback, Turnal territory) | High engineering cost, crowded field, cannot be enforced against a non-cooperative agent from a stdlib CLI | Rejected |
| 2 | Ghost-API / hallucinated-package verifier | Requires registry access and per-language symbol databases; conflicts with offline and zero-dependency constraints | Rejected |
| 3 | Declared behavioural manifest replayed against two locked trees, with hash-chained receipts and explicit unverified-surface accounting | Narrow, falsifiable, fully offline, 30-second demo, honest about coverage | **Chosen** |
| 4 | Generic "semantic diff" or review-risk scorer | Heuristics without executable evidence; high false-positive rate; too easy to fake a demo | Rejected |

Approach 3 survived adversarial review only after being reduced from "a verifier of AI-generated code" to "an evidence emitter". Its 15 survival requirements are in `docs/01-research.md`; the spec maps them to test IDs.

## What is left to the builder

Module topology, error taxonomy, normaliser set, hashing scheme, CLI surface, and the audit protocol are in `docs/03-spec.md` and `docs/04-architecture.md`. The controller decides any ambiguity as a recorded ruling in `LEDGER.md`.

## Honest novelty statement

A bounded prior-art search on 2026-11-10 found no mature, popular, standalone OSS tool combining (a) auto-derived command manifests, (b) pinned environment identity with fail-closed comparison, (c) hash-chained reproducible receipts, and (d) explicit diff-coverage ("unverified") accounting in one offline stdlib-only CLI. Every individual primitive has predecessors. **This is a claim about a combination and a workflow, not a claim that no similar function exists anywhere in the world.** Absence from a bounded search does not establish nonexistence. A 105k-star outcome is not an engineering target; it depends on distribution and timing that this project does not control. See `docs/01-research.md`.
