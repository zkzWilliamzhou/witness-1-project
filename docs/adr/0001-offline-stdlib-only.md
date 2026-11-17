# ADR-0001 - Offline, standard library only

Status: accepted. Date: 2026-11-10.

Decision: witness imports only the Python 3.10+ standard library and its own package. No network call in the hot path. No telemetry, no accounts, no uploads.

Why: the tool produces evidence about a local repository. A tool that phones home cannot be trusted to keep captured command output local, and a registry dependency would make the receipt non-reproducible. Offline execution makes the 30-second demo possible on a fresh checkout.

Consequence: no kernel-level sandbox, no cross-language symbol database, no registry lookups. These are documented limitations, not hidden ones. `network: deny` is best-effort (ADR-0003).

Revisit if: the project adds OS-specific kernel-enforced isolation. That requires a platform adapter and a new receipt field, and must go through a new spec version.
