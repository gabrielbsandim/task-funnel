# task, the premise of a risky change

In 82 risky tasks the request or the first draft was false in 30: an import that would have
counted the same revenue twice, a password reset that signed nobody out, a switch every
permission check ignored. Each would have shipped as a correct pull request against a wrong
spec, and nobody after this point questions the spec.

Settle each one with a command or a line of code, never from the request:

1. **Does the problem exist?** For a bug, the input that gives the wrong output. For a
   feature, that the behaviour is absent today.
2. **Can the new rule be reached?** Follow the value from where it enters (a form, a
   webhook, an import) to where the rule reads it, through every parser, default and filter.
3. **Does anything already do this?** Search the issue's names and their synonyms.
4. **Do the sources agree?** The issue, the binding documents and the code. Two that
   disagree are a decision, not a detail.
5. **Where does the defect live?** Grep every caller of the function at fault. A defect in
   shared code is fixed there, and the spec names that file.

## What the spec holds

The objective in one sentence, the files that may change, the criteria with the test that
proves each, the boundary value of every rule, and at most five inputs or paths where this is
likely to break, one of them the worst an outsider can send. Then what applies from here:

| Scope | What must hold |
| --- | --- |
| Money | every path that spends records the spend, the one that throws included; a cap sums an aggregate, never a rounded per-row value |
| External call | it has a timeout and a `catch`, and the `catch` logs what was lost |
| A value an outsider can shape | what it may reach, how large, deep or frequent it may be, and a safe result past that by default |
| Untrusted inbound | the response code is chosen for the sender; a path that always answers 200 must not swallow a retry |
| Prose it touches | a comment, document or help entry the change falsifies moves in the same commit |

A gap you can see in what was asked is an acceptance criterion, not a remark: "it is rare"
is your judgement of somebody else's risk. It is left open only when closing it
contradicts the request or outweighs the change.
