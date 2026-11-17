# 02 — Product contract v1.0

Owner: agent 1. Status: frozen.

## User
A developer who accepts patches from an AI coding agent (Claude Code, Cursor, Copilot, Codex, Aider, or a human who behaves like one) and has less than two minutes to review a change.

## Job
"Before I merge this patch, tell me which observable behaviours of my declared commands changed, and which changed files my evidence never touched."

## Inputs
- A repository root (any directory).
- `.witness/manifest.json` — created by `witness init`, editable, versioned.
- A locked `.witness/receipt.json` and `.witness/tree.json` produced by `witness lock` on the pre-agent state.

## Outputs
- A human report with four always-present buckets: `unchanged`, `drift`, `inconclusive`, `unverified`.
- A machine-readable `--json` report with `observed`, `ignored`, `inconclusive`, `unknown`.
- A hash-chained, redacted, reproducible receipt.
- An exit code from a fixed contract (0/1/2/3/4/5).

## Success metric (falsifiable, not stars)
On the shipped evaluation corpus, `witness` reports drift for every case where an observable output of a declared command changed, reports `unverified` for every changed file outside declared `touches`, produces zero false drift on benign whitespace/comment changes, and fails closed on environment mismatch. Reproducibility: two runs against the same tree produce byte-identical receipts. Setup: `init` + `lock` complete in under 30 seconds offline.

## Non-goals / anti-goals
See `superpowers/specs/2026-11-10-witness-design.md`. In particular: no single SAFE verdict, no silent normalisation, no correctness claims, no authorship attribution.

## Error contract
Every user-facing failure is `E_<CODE>: <short message>` plus a remediation line, with an exit code from the fixed map. No traceback, no internal absolute path, no environment value.

## Offline / dependency compliance
Python 3.10+ standard library only. No imports outside the stdlib and this package. No network call in the hot path. No telemetry. No accounts. Reports are written only under `<root>/.witness/`.

## Acceptance
Every clause above maps to a test ID in `docs/03-spec.md`. A clause without a test ID is not part of the contract.
