# 08 — Cross-platform statement

Audit round 8 probed Windows-like path semantics. A real Windows run was NOT performed in this environment (POSIX Linux sandbox, CPython 3.10).

## What is explicitly supported

- POSIX: Linux, verified by the full test suite, 12 audit rounds and the 56-case behaviour oracle.
- macOS: expected to work (same POSIX primitives), but not executed here. `resource`, `os.O_NOFOLLOW`, `os.fsync` on a directory and `start_new_session` are all available.

## What is not verified

- Native Windows execution. No Windows runner was available. This is stated plainly rather than implied.

## Windows-like path probes (audit round 8, all pass)

`safe_relpath` rejects on every platform:

| Input | Reason |
|---|---|
| `C:/x`, `C:\x` | drive prefix / backslash |
| `a\b`, `\\server\share` | backslash separator |
| `a/∕b`, `a/／b`, `a/⁄b`, `a/⧸b` | unicode separator look-alikes |
| `a\x00b`, surrogates | NUL / surrogateescape ambiguity |

`os.sep` is used when converting a validated relative path to a filesystem path. `ntpath` ambiguity is avoided by rejecting the ambiguous forms instead of normalising them.

## Platform-dependent behaviour that is deliberately not normalised away

- `RLIMIT_*` limits apply only on POSIX (`resource` import fails on Windows → `_make_limits` returns `None`; wall-clock timeout and output caps still apply).
- Directory `fsync` is best-effort: wrapped in `try/except OSError`.
- `os.O_NOFOLLOW` / `os.O_DIRECTORY` are used when present; the symlink check itself is `DirEntry.is_symlink()`, which is cross-platform.
- File permission bits are recorded as a portable `exec` boolean, not a raw mode.
- Child environment always pins `LANG=C`, `LC_ALL=C`, `TZ=UTC`, `PYTHONHASHSEED=0`, so locale- and hash-order-dependent output is stable.

## Contract

The receipt's `env_fingerprint` includes `platform.system()` and `platform.machine()`. Running `check` on a different OS produces `inconclusive` (exit 2) rather than a false clean result. That is the fail-closed behaviour required by S7.2.
