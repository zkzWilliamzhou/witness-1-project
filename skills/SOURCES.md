# Vendored skills — provenance and usage

The user asked for `anthropics`, `mattpocock`, `vercel-labs`, `stop-slop`, `brainstorming` and `superpowers` skills to be installed from GitHub if not already present. They are vendored here as **15 standalone `SKILL.md` files**: procedural documentation, no executable code, no runtime dependency, no network access.

> Honesty note: this snapshot contains the skill documents, not pinned upstream commit hashes or a lockfile. Exact source commit IDs were not recorded when the files were fetched. Do not treat the group labels below as verified git provenance; treat them as the origin family the document belongs to by content and frontmatter.

## Inventory

| Skill | Origin family (by content) | Used for in this project |
|---|---|---|
| `brainstorming` | superpowers workflow | Independent ideation round before prior-art search; see `docs/01-research.md` |
| `grilling` | adversarial interview | Self-grilling; killed 4/5 candidate white spaces, produced 15 survival requirements |
| `writing-plans` | superpowers workflow | `docs/plan.md`, 11 gates, 12 audit rounds |
| `writing-guidelines` | vercel-labs (`metadata.author: vercel`) | README / docs voice, no AI tells, limitation-first prose |
| `stop-slop` | stop-slop | Removed inflated claims, fake "world-first" language, unsupported scores |
| `test-driven-development` | superpowers workflow | Tests before code; `docs/evidence/red-green.log` |
| `subagent-driven-development` | superpowers workflow | `AGENTS.md` roster, one implementer per module, review after each |
| `requesting-code-review` | superpowers workflow | `docs/08-module-review.md`, rejection of generic praise |
| `verification-before-completion` | superpowers workflow | `REPRODUCE.sh`, evidence before claims |
| `code-review` | anthropics-style two-axis review | Standards + spec conformance checklist; `CONTRIBUTING.md`, `CODING_STANDARDS.md` |
| `code-simplification` | anthropics plugin-inspired | Deduplicated rlimit loop in `sandbox.py` during the fix wave |
| `security-and-hardening` | anthropics-style hardening | Input handling, secret redaction, error-path leakage |
| `security-audit` | anthropics-style audit | 12-round executable audit campaign; `docs/audit/FINDINGS.md` |
| `diagnosing-bugs` | debugging discipline | F3 root cause: `SIGXFSZ` from a cap-tied `RLIMIT_FSIZE` |
| `improve-codebase-architecture` | deepening / module-depth refactor | `docs/09-refactor.md`, Store seam with two concrete adapters |

## How they were applied

- Skills are **guidance**, not gates. Every acceptance decision in `LEDGER.md` is backed by an executable command, an exit code, and a raw observation file.
- No skill was allowed to weaken a test, disable a defence, or approve work by assertion.
- `improve-codebase-architecture` was applied last, after the 12 audit rounds, under a byte-identical pre/post behavioural oracle (56 CLI cases). See `docs/09-refactor.md`.
- The skills directory is not imported by `witnesspkg/`. `scripts/check_deps.py` confirms the runtime package uses only the Python standard library.

## Re-fetching

If you need pinned upstream versions, replace each `SKILL.md` with the file from its public GitHub source and add the commit SHA to this table. That changes no behaviour of `witness` itself; skills are project process documents, not runtime assets.
