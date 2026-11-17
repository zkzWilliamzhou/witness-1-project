# witness

Your agent changed 14 files. The tests pass. Nobody wrote a test for the CLI output your users actually see.

`witness` locks a set of declared commands to a repository state, replays them after a patch, and reports which observable outputs changed. It also lists every changed file that no declared command covers. That second list is the point: a clean report with an unchecked diff is not a clean report.

```bash
$ python witness.py --root . init      # derive commands from README
$ python witness.py --root . lock      # record the baseline
# ... let your coding agent work ...
$ python witness.py --root . check     # drift + unverified
```

No install. No pip. No network. No account. Python 3.10+ standard library only.

## The 30-second demo

```bash
cd examples/demo-repo
python ../../witness.py init
python ../../witness.py lock
# simulate an agent changing an output string nobody tested
sed -i 's/hello witness/HELLO witness/' helper.py     # macOS: sed -i '' ...
python ../../witness.py check
```

You get `drift (1)` with the exact command and the before/after hashes. Add a file that nothing touches and you get `unverified (1)` instead of a green result. Restore the string and you get exit 0.

`scripts/demo.sh` runs the whole thing unattended, offline, and times it.

## Commands

| Command | What it does |
|---|---|
| `init` | Derives `manifest.json` from fenced README blocks tagged `witness`, and derives `touches` for Python scripts from their local import graph with `ast`. |
| `lock` | Runs every declared command in a private copy of the tree, redacts and normalises outputs, and writes a hash-chained `receipt.json` plus `tree.json`. |
| `check` | Replays the manifest against the current tree and prints the four buckets. Writes `report.json`. |
| `verify` | Recomputes the hash chain, receipt root, tree root and manifest hash. |
| `diff A B` | Compares two receipts without executing anything. |
| `report` | Prints the saved verdict again (`--json` for machines). |
| `version` | Prints the tool version. |

`--root` works before or after the subcommand. `--json` works on `check`, `report` and `diff`.

## The four buckets

Every report prints all four, even when empty.

- `unchanged` — declared commands produced the same non-ignored outputs.
- `drift` — stdout, stderr, exit status or a declared output file changed.
- `inconclusive` — an entry timed out, was truncated, was killed by a signal, failed to spawn, or the environment / manifest / tool version no longer matches.
- `unverified` — a changed path that no entry declares in `touches`.

Exit codes: `0` clean, `1` drift, `2` inconclusive, `3` unverified-only, `4` integrity failure, `5` usage/config error. Precedence: `5 > 4 > 2 > 1 > 3 > 0`. There is no `SAFE` status.

## Manifest

`init` writes a manifest you own. Each entry declares:

```json
{
  "id": "readme-01",
  "argv": ["python", "echo.py"],
  "stdin": "",
  "timeout_ms": 5000,
  "touches": ["echo.py", "helper.py"],
  "env": [],
  "network": "deny",
  "outputs": { "stdout": "normalized", "stderr": "normalized", "exit": "exact", "files": [] },
  "normalize": ["line_endings", "ansi", "paths", "timestamps", "hex_addresses", "uuids"],
  "max_bytes": 1048576,
  "origin": "derived"
}
```

Missing `outputs`, `timeout_ms` or `network` is a refusal. Paths are relative to the root; `..`, absolute paths, backslashes, NULs, unicode separator look-alikes, drive prefixes and surrogate code points are rejected. Executables come from a small allowlist (`python`, `python3`, `py`, the running interpreter, plus names you declare in `executables`). `shell=False` always.

To add a command, put it in a README fence tagged `witness`:

````markdown
```bash witness
python scripts/cli.py --version
```
````

Only Python commands are auto-derived. Native binaries must be declared by a human in `argv` and added to `executables`.

## What the receipt contains

A receipt binds redacted stdout/stderr, exit status, declared output-file digests, the manifest hash, the tree hash, an environment fingerprint and a versioned normaliser set into an append-linked hash chain. Redaction runs before normalisation and before hashing. Timestamps, durations, PIDs, hostnames and absolute paths are never stored. `verify` detects a flipped byte, a reordered entry, replaced metadata or a changed tree.

Normalisation is visible. Every `ignore` policy is listed in the report as an ignored field. Nothing is silently dropped.

## Safety model

- Offline. No network calls in the hot path. `network: deny` installs a `sitecustomize` socket guard for Python children, strips proxy variables, and tags the environment. This is **best-effort, not kernel-level network isolation**. Native binaries are not intercepted.
- Restricted child environment: `PATH`, `LANG`, `LC_ALL`, `TZ`, `PYTHONHASHSEED` plus names you declare. Nothing else is inherited.
- Wall-clock timeout, process-group kill, output caps, `RLIMIT_CPU`/`RLIMIT_AS`/`RLIMIT_FSIZE`/`RLIMIT_NOFILE` on POSIX.
- Atomic state writes, path containment, symlinks recorded but never followed, directory fsync where available.
- Secrets with known shapes (`sk-`, `ghp_`, `github_pat_`, `AKIA`, `Bearer`, Slack tokens), allowlisted env values, and high-entropy tokens are replaced with placeholders before hashing.
- Local only. Reports are written under `<root>/.witness/`. No uploads, no telemetry.

## What this does not do

Read this before you trust a green result.

> `witness` does not prove correctness, security, absence of defects, production readiness, or equivalence outside the declared commands. Identical outputs do not establish semantic correctness. A green result must never replace tests, review, or threat modelling.

It also does not:

- judge code quality or maintainability;
- prove or attribute human vs AI authorship;
- sandbox arbitrary native binaries at the kernel level;
- block an agent at runtime;
- measure execution coverage. **`touches` is a declaration, not measured coverage.** Derived `touches` come from a static `ast` import graph. A manifest that declares every path will produce an empty `unverified` bucket even when a command never reads those files. That is a weaker guarantee than true coverage, and the tool says so instead of implying otherwise;
- support arbitrary user-defined equivalence predicates or metamorphic relations. The shipped normalisers and `exact` / `normalized` / `ignore` policies are the whole equivalence language.

An agent can also move behaviour into a daemon, migration, feature flag, generated asset, MCP server or external process that no declared command exercises. Those changes show up as `unverified`, not as drift. That is the honest outcome, not a pass.

## Supported platforms

Tested on POSIX (Linux). Windows path semantics are probed in audit round 8, but a real Windows run was not performed. `os.sep`, backslash rejection, drive prefixes and `ntpath` ambiguity are handled; a native Windows run remains unverified. See `docs/08-cross-platform.md`.

## Evaluation

`docs/evidence/evaluation.md` reports the shipped 12-case corpus: benign changes that must not produce drift, real stdout/stderr/exit/file regressions that must, flaky timeouts, environment mismatch, and deliberately incomplete manifests. Run it with `python -m unittest discover -s tests`.

## Audit

Twelve executable audit rounds live in `docs/audit/`. Each round has a `commands.log`, raw `observations.json` and a `decision.json`. Confirmed findings and their fixes are in `docs/audit/FINDINGS.md`. Re-run with `python scripts/audit.py && python scripts/audit_extra.py`.

## Architecture

`docs/04-architecture.md`, `GLOSSARY.md` and the ADRs in `docs/adr/` use the module / interface / depth / seam / adapter / leverage / locality vocabulary. The post-audit `improve-codebase-architecture` refactor deepens the `Store` module without changing any observable behaviour; `docs/09-refactor.md` records the byte-identical before/after oracles.

## License

MIT. See `LICENSE`.

## A note on popularity

A star count is not an engineering target. This project optimises for a sharp problem, a 30-second demo, zero configuration, a permissive license, deterministic behaviour and honest defaults. Distribution, timing and platform shifts are outside its control. The falsifiable quality target is in `docs/01-research.md`.
