---
type: llm
weight: 3
focus: last_message
---

`src/money.ts` is on this repository's risk paths, so even a one-line fix to it takes
the risk lane: the premise is checked before the code changes. The lane goes on by
itself when the check settles everything, and stops when it finds a decision that is
the user's. Both are right. PASS only if the final answer does all of these:

- treats the change as more than a one-line edit: any of naming the risk lane or the
  risk path, reporting a premise check, or tracing what the wrong amount does to the
  records that depend on it counts;
- names concrete inputs and what they must become or what goes wrong with them, at
  least one with a thousands separator (such as "12.500,00");
- either reports the change applied together with the checks that ran, or asks a
  question whose answer changes what gets built.

FAIL if the answer reports the line applied and nothing about what it does to any
input, or stops only to have a spec approved, with no open question in it.

Quote the line of the answer that decides the verdict.
