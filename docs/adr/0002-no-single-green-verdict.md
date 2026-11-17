# ADR-0002 - No single green verdict

Status: accepted. Date: 2026-11-10.

Decision: every report always contains four buckets - unchanged, drift, inconclusive, unverified. There is no PASS, SAFE, or OK status. `ignored` output classes are always listed. A green result (exit 0) means only: no drift among declared commands, no inconclusive entry, environment identity matched, and every changed path was declared as touched.

Why: the adversarial review identified false assurance as the principal risk. A developer who sees SAFE may skip tests, review or threat modelling. A tool that hides its own coverage gap is more dangerous than no tool.

Consequence: exit 0 is narrow and must be explained in the README. An unchanged report with unverified paths exits 3, not 0. Environment mismatch exits 2 even when every output matches.

Revisit if: never. This is a load-bearing safety property. Removing it requires stopping the project.
