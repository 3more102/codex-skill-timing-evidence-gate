---
name: timing-evidence-gate
description: Compare normalized local post-route timing evidence and choose the fastest defensible candidate under a declared comparable design, technology, constraints, toolchain, required corners, and routing DRC. Use for benign educational or civilian digital-design timing report review, especially setup/hold corner conflicts or incomplete comparisons. Not for parsing native vendor reports or certifying signoff.
---

# Timing evidence gate

Use the bundled deterministic comparison helper rather than ranking rows by
their reported headline clock alone.

1. Ask the user to identify the intended reference context and all required
   corners; use a supplied declaration if available. Do not drop adverse corners
   to obtain a winner. Do not infer missing slacks, units, or DRC counts.
2. Read [references/schema.md](references/schema.md) when constructing or auditing
   the normalized JSON. Preserve evidence provenance separately and normalize only
   fields that were actually supplied. The helper does not extract raw reports.
3. Run `python3 <skill-dir>/scripts/audit_timing.py <local-evidence.json>`.
   Treat exit 2 as invalid input, not a successful audit. Exit 1 means no eligible
   run; exit 0 means at least one passes the declared gate.
4. Report the fastest eligible candidate(s) and the reasons each faster rejected
   row is ineligible. A zero slack is review-only. A timing period implies a
   declared target clock rate, not the demonstrated maximum operating frequency.
   Keep setup/hold and DRC evidence separate, and identify incomplete corners.
5. State the limits: the gate checks supplied normalized records only; it does
   not prove constraint validity, parasitic extraction, functional equivalence,
   signoff, fabricated silicon frequency, or independently verified provenance.

For a synthetic demonstration use the repository's `examples/comparison.json`.
Never substitute synthetic results for real measurements.
