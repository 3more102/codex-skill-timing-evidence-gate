# Normalized schema v1

A JSON object with exactly:

- `schema_version`: integer 1.
- `reference_context`: object with five nonempty identifiers: `design_id`,
  `technology`, `flow_stage` (must be `post-route`), `constraints_id`,
  `toolchain_id`. They are declared opaque identifiers, not independent checksums.
  Use IDs that encode the complete relevant design, target/device/library, report
  stage, constraints/policy, tool and version/configuration. Compare exact strings.
- `required_corners`: array of 1–32 distinct, case-unambiguous corner identifiers.
  The user must declare the complete set; no default corner is inferred.
- `runs`: 1–500 objects, unique `run_id` (case-insensitive duplicate rejection).
  Available fields: `context` with the five reference keys; `units` (`ns` or
  `ps`) applies to period and all slacks; `period` positive JSON number;
  `routing_drc` nonnegative JSON integer up to 1e9; `corners` object with
  declared corner IDs containing `setup` and `hold` signed JSON numbers.
  Omit unknown evidence rather than filling with zero/null. Any missing required
  evidence is recorded. Unexpected keys, duplicate keys, undeclared corners
  (including wrong case), unsupported units, nonfinite values, numeric strings,
  boolean numbers and invalid types invalidate the entire audit.

Identifiers use 1–80 ASCII characters from letters, digits, underscore, period,
colon, plus, slash and hyphen, starting with a letter or digit. Times use exact
decimal input with at most 30 significant coefficient digits and decimal
exponents from −20 to +20; magnitude ≤1e12 in supplied units. Normalized
period must be from 1e-9 through 1e15 ps. Input ≤1 MB. No external tool,
network, plugin, raw report import or file modification.

## Decision precedence

For each valid row: context mismatch → **NOT_COMPARABLE**; else missing evidence
→ **INCOMPLETE**; else negative setup/hold or nonzero DRC → **FAIL**;
else any signed zero slack → **REVIEW_ZERO_MARGIN**; else **PASS**.
The report retains all four reason lists even when a higher-priority status
wins. Exact decimal comparison prevents rounded ties: all equally fastest
passing run IDs are returned, sorted lexically. No winner if none pass.
Reported clock in MHz is 1,000,000 / period_ps, rounded to six decimal places
for display only; selection uses the exact normalized period.

Use one normalized record per candidate. If a source report does not contain
a required corner or trustworthy DRC count, leave that field absent. Do not
claim this gate verifies tool correctness, SDC completeness, timing paths,
functional checks, PVT coverage, LVS/DRC completeness, or real silicon.
