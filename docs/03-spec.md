# witness — frozen specification v1.0

Status: FROZEN. Any edit creates v1.1 and requires a new test ID.
Input: `02-product-contract.md@v1.0`, `superpowers/specs/2026-11-10-witness-design.md@v1.0`
Terminology: `GLOSSARY.md`. Architecture vocabulary: module / interface / depth / seam / adapter / leverage / locality.

## S1 Entry point and constraints

- S1.1 `python -m witnesspkg` and `python witness.py` both work from any cwd with `--root`.
- S1.2 Only Python 3.10+ standard library. No third-party import. No network call in the hot path.
- S1.3 No timestamp, duration, PID, hostname or absolute path is written into a receipt.
- Test IDs: T-S1-1, T-S1-2, T-S1-3.

## S2 State files

- S2.1 State lives in `<root>/.witness/`: `manifest.json`, `tree.json`, `receipt.json`.
- S2.2 All state files are written atomically: temp file in the same directory, flush + fsync, `os.replace`, directory fsync where available.
- S2.3 A state file whose JSON is malformed, has an unknown `version`, or fails schema validation produces exit 5 with a structured error, never a traceback.
- S2.4 `.witness/`, `.git/`, and symlinks are excluded from the tree digest; symlinks are recorded as `symlink` entries and never followed.
- Test IDs: T-S2-1..T-S2-4.

## S3 Manifest

- S3.1 Schema `version: 1`, `entries: []`, each entry: `id` (unique, `[a-z0-9_-]{1,64}`), `argv` (non-empty list of strings, first element resolved through a restricted executable allowlist), `stdin` (string), `timeout_ms` (1..120000), `touches` (list of safe relative paths), `env` (allowlist of environment variable names), `network` (`deny`|`allow`), `outputs` (`stdout`,`stderr`,`exit` each `exact`|`normalized`|`ignore`; `files` list of safe relative paths), `normalize` (subset of the versioned normaliser names), `max_bytes` (1..8388608).
- S3.2 Missing declaration → execution refused. A command with no `outputs` policy, no `timeout_ms`, or no `network` declaration is invalid.
- S3.3 `witness init` derives entries from README fenced blocks tagged `witness` and from `python <script>` commands; it derives `touches` for Python entry scripts by walking local imports with `ast`. Derived entries are written to the manifest with `origin: "derived"`.
- S3.4 Any path in a manifest (`touches`, `outputs.files`, `--root`, `--manifest`, file output names) that is absolute, contains `..`, a NUL, a backslash separator on POSIX, a Windows drive prefix, or resolves outside the root is rejected with exit 5 and the same stable error code `E_PATH`.
- Test IDs: T-S3-1..T-S3-6.

## S4 Sandbox execution

- S4.1 Each entry runs in a fresh private copy of the tree under a temp root; `cwd` is that copy; `shell=False`.
- S4.2 Environment is an explicit allowlist: `PATH`, `LANG`, `LC_ALL`, `TZ`, `PYTHONHASHSEED`, plus names in `entry.env`. Nothing else is inherited. `WITNESS_NETWORK_DENY=1` is set when `network: deny`.
- S4.3 `network: deny` installs a Python `sitecustomize` guard in the sandbox that raises on socket creation for commands run through a Python interpreter. This is best-effort for native binaries and is documented as such; the report never claims kernel-level network isolation.
- S4.4 POSIX: `RLIMIT_CPU`, `RLIMIT_AS`, `RLIMIT_FSIZE`, `RLIMIT_NOFILE`, `RLIMIT_NPROC` where available. All platforms: wall-clock timeout via `communicate(timeout=...)`, process-group kill on timeout, output truncation at `max_bytes`.
- S4.5 stdout/stderr are captured as bytes, decoded with `utf-8` + `surrogateescape`, never assumed to be valid UTF-8.
- S4.6 A timeout, a non-zero spawn failure, an rlimit kill, or a truncated output makes the entry `inconclusive`, never `unchanged`.
- Test IDs: T-S4-1..T-S4-6.

## S5 Canonicalisation, redaction, hashing

- S5.1 Normalisers run in a fixed, recorded order: `line_endings`, `ansi`, `paths`, `timestamps`, `hex_addresses`, `uuids`. Names are versioned in the receipt.
- S5.2 Redaction runs BEFORE canonicalisation and before hashing. It replaces any allowed env value, and matches `sk-`, `ghp_`, `github_pat_`, `AKIA`, `Bearer `, `xox[baprs]-`, and high-entropy tokens (>=32 chars from the base64/hex alphabet), with a stable placeholder. The receipt records which rules fired, never the value.
- S5.3 `sha256` over canonical UTF-8 JSON with sorted keys, no whitespace, `ensure_ascii=True`, `separators=(',',':')`. The same function is used before and after the architecture refactor.
- S5.4 Every output class with policy `ignore` is recorded as `ignored`, not as an empty match.
- Test IDs: T-S5-1..T-S5-5.

## S6 Receipt and hash chain

- S6.1 A receipt contains `version`, `tool_version`, `manifest_sha`, `tree_root`, `env_fingerprint`, `normalizers_version`, `entries[]`, `root`.
- S6.2 `env_fingerprint` is a hash of: Python version, OS name, machine, filesystem encoding, locale, `TZ`, tool version, and the sorted allowlisted env names+hashed values. It contains no raw values.
- S6.3 Each entry stores `id`, `argv`, `stdin_sha`, `policy`, `normalizers`, `status`, `exit_code`, `stdout`/`stderr` (redacted, canonicalised text), `stdout_sha`, `stderr_sha`, `files` (relative path + sha + size), `prev`, `hash`.
- S6.4 `prev` of entry i is `hash` of entry i-1; the first is 64 zeros. `root = sha256(canonical(entries) + manifest_sha + tree_root + env_fingerprint)`.
- S6.5 `witness verify` recomputes the chain and the tree root. A flipped byte, reordered entry, changed metadata, or replaced file → exit 4.
- Test IDs: T-S6-1..T-S6-5.

## S7 Comparison and verdicts

- S7.1 `witness check` re-runs the manifest against the current tree and compares to the locked receipt.
- S7.2 If `env_fingerprint`, `tool_version`, `manifest_sha`, or `normalizers_version` differ → overall `inconclusive` (exit 2). No green result is emitted on an environment mismatch.
- S7.3 Per entry: `unchanged` (all non-ignored output classes equal), `drift` (any non-ignored class differs), `inconclusive` (S4.6), `ignored` (all classes `ignore`).
- S7.4 `unverified`: every path in the tree diff against `tree.json` that is not named in any entry's `touches` and is not under `.witness/` is listed. A `touches` entry that no longer exists is `inconclusive`.
- S7.5 A report always contains the four buckets. It never contains a single `SAFE` / `PASS` flag. `ignored` and `inconclusive` are always printed even when empty.
- S7.6 Exit codes: `0` clean (no drift, no inconclusive, no unverified, env identical); `1` drift; `2` inconclusive (any cause); `3` unverified-only; `4` integrity failure; `5` usage/config/invalid state. Precedence: `5 > 4 > 2 > 1 > 3 > 0`.
- S7.7 `witness diff <a> <b>` compares two receipt files without executing anything. Same bucket logic, no `unverified` section.
- S7.8 `--json` emits a machine-readable report with `observed`, `ignored`, `inconclusive`, `unknown` arrays; the human summary is derived from the same object.
- Test IDs: T-S7-1..T-S7-8.

## S8 Errors and disclosure

- S8.1 No traceback, internal absolute path, environment value, or stack frame is printed to stdout/stderr for any user-facing error. Errors are `E_<CODE>: <short message>` plus a remediation line.
- S8.2 The README states verbatim: this tool does not prove correctness, security, absence of defects, production readiness, or equivalence outside the declared commands; identical outputs do not establish semantic correctness; a green result must never replace tests, review, or threat modelling.
- S8.3 Local-only by default. No accounts, no telemetry, no uploads. Reports are written only under `<root>/.witness/`.
- Test IDs: T-S8-1..T-S8-3.

## S9 Behaviour preservation (architecture refactor gate)

- S9.1 A golden corpus of at least 24 cases is captured before the refactor: stdout bytes, stderr bytes, exit code, JSON field order, file digests, relative paths, event order.
- S9.2 The same corpus is replayed after the refactor. Every oracle must match byte for byte. Any difference reverts the refactor.
- S9.3 No test may be edited, skipped, or added between the pre and post capture.
- Test IDs: T-S9-1..T-S9-3.

## Acceptance trace

| Survival requirement (griller) | Spec items | Test IDs |
|---|---|---|
| 1 declare commands, inputs, artifacts, env, fs scope, network, timeout, post-conditions | S3.1, S3.2, S4.2, S4.4 | T-S3-1..2, T-S4-2, T-S4-4 |
| 2 environment identity hashed and fail-closed | S6.2, S7.2 | T-S6-2, T-S7-2 |
| 3 explicit exact/normalized/ignore per output class | S3.1, S5.4 | T-S3-1, T-S5-4 |
| 4 structured golden outputs and equivalence predicates | S5.1, S6.3, S7.8 | T-S5-1, T-S7-8 |
| 5 distinguish observed / ignored / unknown / inconclusive | S7.3, S7.5, S7.8 | T-S7-3, T-S7-5 |
| 6 secrets, out-of-scope files, network payloads never in default reports | S5.2, S2.4, S8.1 | T-S5-2, T-S8-1 |
| 7 reproducible from the artifact alone | S1.3, S6.1, S6.4 | T-S1-3, T-S6-1 |
| 8 evaluation set with benign / real / flaky / env-mismatch / incomplete cases | `tests/test_corpus.py` | T-S7-1..8 |
| 9 measure false positives, misses, setup time, maintenance | `docs/evidence/evaluation.md` | T-S7-1 |
| 10 fail when a side effect escapes declared capture scope | S2.1, S3.4, S7.4 | T-S3-4, T-S7-4 |
| 11 README disclaimer | S8.2 | T-S8-2 |
| 12 machine-readable reports citing command, hashes, env contract, rules | S7.8, S6.3 | T-S7-8 |
| 13 explicit supported platforms | S1.1, S4.4, `docs/08-cross-platform.md` | T-S1-1 |
| 14 local-only, no accounts/telemetry | S1.2, S8.3 | T-S1-2 |
| 15 bypass test: change outside declared scope reported as unverified | S7.4 | T-S7-4 |
