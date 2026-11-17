# ADR-0003 - Best-effort network deny, honestly labelled

Status: accepted. Date: 2026-11-10.

Decision: `network: deny` installs a `sitecustomize` guard into the sandbox that raises on socket creation for commands executed through a Python interpreter, strips proxy variables from the child environment, and sets `WITNESS_NETWORK_DENY=1`. Native binaries are not intercepted. The report and README state that this is NOT kernel-level network isolation.

Why: a strict offline constraint rules out registry lookups, but the manifest may legitimately declare a command that needs no network. A stdlib-only CLI cannot enforce a kernel boundary without an OS-specific adapter. Claiming otherwise would be false assurance.

Consequence: an entry declared `deny` that runs a native binary can still reach the network. The user must declare `network: allow` for such commands, which is recorded in the receipt. Audit round 8 checks that no claim of full isolation appears anywhere.

Revisit if: a platform adapter with a real network namespace lands. It must be a second concrete adapter at a real seam, and requires a new spec version.
