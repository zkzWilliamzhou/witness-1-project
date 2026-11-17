# GLOSSARY — domain vocabulary

Used in every architecture suggestion and every code comment. Do not drift into "service", "component", "API", "boundary" when these terms apply.

| Term | Meaning in witness |
|---|---|
| **Root** | The repository directory the user points at with `--root`. All other paths are relative to it. |
| **Manifest** | The human-owned, versioned declaration of commands, inputs, output policies, filesystem scope, network policy and timeouts. Authority for what gets executed. |
| **Entry** | One declared command inside a Manifest, with a stable `id`. |
| **Touches** | The set of repository-relative paths an Entry declares as exercised. Derived for Python entry scripts from the local import graph. |
| **Tree Snapshot** | A sorted, content-hashed inventory of the Root, excluding `.witness/` and `.git/`, recording symlinks without following them. |
| **Tree Root** | The sha256 of the canonical Tree Snapshot. |
| **Observation** | The captured, redacted, canonicalised result of running one Entry: stdout, stderr, exit status, declared output files, and a status. |
| **Receipt** | The append-linked, hash-chained evidence bundle binding Observations to a Manifest hash, Tree Root and Environment Fingerprint. |
| **Environment Fingerprint** | A hash of the pinned execution identity (Python, OS, machine, encoding, locale, TZ, tool version, allowlisted env names and hashed values). Never contains raw values. |
| **Hash Chain** | The per-Entry `prev`/`hash` linkage and the Receipt `root`. |
| **Verdict** | The four-bucket classification: unchanged, drift, inconclusive, unverified. Never a single PASS. |
| **Unverified** | A changed path in the Tree Snapshot diff that no Entry declares in `Touches`. This is the diff-coverage gap, not a code-coverage measurement. |
| **Inconclusive** | An Entry that failed, timed out, was truncated, or whose environment identity does not match. Never treated as unchanged. |
| **Normaliser** | A named, versioned, ordered transformation applied to an Observation before hashing. |
| **Store** | The module that owns state layout, path containment, atomic writes, schema validation and integrity. |
| **Adapter** | A concrete implementation satisfying the Store interface at the Store seam: `DiskStore` or `MemoryStore`. |
| **Module** | Anything with an interface and an implementation. |
| **Interface** | Everything a caller must know: types, invariants, ordering, error modes, side effects. |
| **Depth** | Leverage at the interface: much behaviour behind a small stable interface. |
| **Seam** | A place where behaviour can be altered without editing callers in place. |
| **Locality** | A change, bug, or piece of knowledge lives in one place. |
| **Deletion test** | Delete the Module. If complexity vanishes it was a pass-through; if it reappears across N callers it was earning its keep. |
