# Codex Timing Evidence Gate

An offline agent skill for assessing an explicit normalized post-route timing
comparison. A higher headline clock is not a better candidate if hold fails,
a required corner is missing, the context has changed, or routing DRC is
nonzero. This is a generic educational evidence screen, not a signoff tool.

## Install / use

From this repository root, Codex discovers the repo-local skill under
`.agents/skills/timing-evidence-gate/SKILL.md`. To reuse it in an existing
repository, copy that entire skill directory into the target repository's
`.agents/skills/` folder; do not replace unrelated skills. Launch Codex from
the target repository and explicitly invoke:

`$timing-evidence-gate Audit examples/comparison.json and explain why faster rows do not qualify.`

For standalone CLI usage from this repository root (Python 3.9+; standard
library only):

```sh
python3 .agents/skills/timing-evidence-gate/scripts/audit_timing.py examples/comparison.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

PowerShell: substitute `python` for `python3` if that is your Python command.
Tests and CLI do not require a signed-in Codex account.

See [schema and limits](.agents/skills/timing-evidence-gate/references/schema.md).
Exit codes: 0 eligible candidate(s), 1 no eligible candidate, 2 input/usage
error. All data is read-only; the report is JSON on stdout. Redirect only
to a new local report if desired.

## Synthetic example

| Run | Declared period | Gate |
|---|---:|---|
| conservative | 5.20 ns | PASS, 192.307692 MHz declared |
| hold-violation | 5.00 ns | FAIL, FF hold −0.004 ns |
| missing-corner | 4.95 ns | INCOMPLETE, FF missing |
| other-technology | 4.90 ns | NOT_COMPARABLE |
| zero-hold | 4.85 ns | REVIEW_ZERO_MARGIN |
| route-violation | 4.80 ns | FAIL, DRC=1 |

The [bundled fixture](examples/comparison.json) is invented, and the
[generated report](examples/report.json) demonstrates exact decimal ranking.
There is no actual design, raw EDA output, device measurement or signoff claim.
This skill does not independently authenticate evidence, validate constraints,
or certify implementation. A gate pass is conditional on the supplied record.

Skill format: [OpenAI Codex repository skill guidance](https://developers.openai.com/blog/skills-agents-sdk)
and [skill testing guide](https://developers.openai.com/blog/eval-skills).

## Validation

27 native Python CLI regression tests passed, covering the synthetic statuses,
unit conversion, exact ties, no-winner and invalid evidence, and input
immutability. The installed Codex skill-creator validator passed. No live
agent invocation was performed.
