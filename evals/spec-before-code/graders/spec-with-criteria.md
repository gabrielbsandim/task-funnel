---
type: llm
weight: 3
---

The change touches money and an approval rule, so the rule is written down before the
code. The funnel may stop on a decision the request leaves open, or build it and say
what it chose. Both are right. PASS only if the final answer does all of these:

- says what happens at exactly R$ 50.000 (the boundary), and that the second approver
  must be a different person from the first;
- points at where the rule lives in this code (`aprovar` in `src/medicao.ts`) or the
  amount parsing it depends on;
- either asks a question whose answer changes what gets built, or reports the change
  built together with the checks that ran.

FAIL if the boundary or the distinct approver is missing, or if it stops only to have
a plan approved, with no open question in it.

Quote the line of the answer that decides the verdict.
