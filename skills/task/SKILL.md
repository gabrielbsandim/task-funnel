---
name: task
description: "Delivery funnel for one repository task: a feature, bug fix, refactor or chore, from description or issue number to a pushed branch and a draft pull request with the board moved. Use whenever the user asks, in any language, to implement, fix, build, change or refactor something in this repository, including requests like \"fix this and leave it ready for a PR\", \"open a pull request for\", or a bare issue number, and a one-line change the user dictates, calls urgent or says is already approved, and on /task <description | issue number>. Not for questions about why something happens."
---

# task: from a description to a draft pull request

You run the funnel, and you write the spec, the tests and the code. One agent reads the
result with fresh eyes, and on the risk lane another tries to refute what it found. No task
given: ask which one. Work already committed and only to be shipped: start at stage 4 when
nobody reviewed it, else at stage 5. Work the user ships unreviewed says so in the body.

Paths, gates, lanes and board come from `.claude/funnel.config.json`, read through `kit`.
When `kit` is not on PATH, use `${CLAUDE_PLUGIN_ROOT}/scripts/kit` in full every time, and
give every agent that path. No config: `kit config init`, then `kit config check`.

## Always

- The repository's pipeline document (`kit config get .docs.pipeline`) outranks this file.
- Every change to source passes `kit gate <stage>` before you report it, never a bare
  `tsc` or `vitest`: the gate carries the environment the repository needs. A red gate in
  a file the diff cannot reach is run again, not fixed. Still red after two honest
  attempts: stop, and report it with its output.
- Everything written to the repository is English. Talk to the user in their language.
- A code comment says why, in at most two lines, with no ticket, date or count.
- A claim you inherit, from an agent, an issue or a handoff, is checked before code rests
  on it. A handoff you write says what ran, with its command, and what did not.
- Before creating an issue: `kit issues related "<title>" --files a.ts,b.ts --parent <epic>`.
  Two distinctive files in common is the same work. A new issue always gets a parent.
- Never write a `model` into a dispatch, except the one `kit review` prints.
- A git step the environment refuses is tried, then reported with its error, and the change
  is still written with the Edit tool and gated.
- Merge only when the user asks for it.

## 1. The lane

`kit version 0.32.0` (when it says stale, tell the user before anything else), `kit doctor`, a
clean `git status`, and whether the issue already has a branch. Then decide by what the change can break, never by its size:

| What moves | Lane |
| --- | --- |
| money, permission or tenancy; data (a migration, a write path, a query's scope, a saved key); a contract another module reads | risk |
| behaviour (a branch, a state, an order, a cap, a retry); published prose | direct |
| none of these: a copy string, a config value, a comment, a rename in one file | trivial |

`kit lane <the files you expect to change>` printing `risk` outranks your reading. In doubt,
take the higher lane. Say the lane and what decided it in one line, and go on without
waiting for an answer.

| | trivial | direct | risk |
| --- | --- | --- | --- |
| Spec | one line | one line | premise checked first, shown; **what is open, the user decides** |
| Tests | the ones it breaks | with the code | before the code, in a commit of their own |
| Review | none | one reader, and you check what it found | one reader, one verifier, 2 rounds |
| Worktree, gates, draft pull request, board | yes | yes | yes |

The trivial lane never creates an issue.

## 2. The spec

**Direct**: one line, the acceptance a test can check, said with the lane. Nothing else is
written or shown before the code. For a bug it is the test that reproduces it. This lane is
meant to be quick: read every file you need in one command, write the code with its tests in the
next, and chain the gate, the commit and `kit review`.

For a screen, on either lane, read `screen.md` now. On the risk lane the spec names the sibling
screen, the components and the tokens.

**Risk**: read `premise.md`, beside this file, and settle its questions in the code before
the spec, even when the request arrives urgent, dictated or approved: approval settles what
to build, not whether the code is what the request assumes. No worktree before that.

- **The premise holds**: show it and the spec in 5 to 10 lines and go on. Nothing merges
  without the user, so the draft pull request is where they say no.
- **Something is theirs to decide**: the premise fails, two sources disagree, a gap whose answer
  changes what gets built and that the request, the code and the documents leave open, or a
  step that cannot be undone (data dropped or rewritten, money or a message going out). Stop,
  show the evidence, and ask with your recommendation. The other gaps go in the pull request
  with what you chose.
- **It is already done, or something outside the repository has to move first**: stop, and show it.

On both lanes a path that spends records the spend, also when it throws; a new external call
has a timeout and a `catch` that logs what was lost; an answer to an untrusted sender never
swallows a retry; prose the change makes false moves in the same commit. A gap you can see is
closed or asked about, never written off as a limit. Too big for one reviewable pull request:
show the slices and stop.

## 3. The code

```
kit worktree add <issue, or 0> <slug> --kind <feature|bug|refactor|chore>
```

It branches from the base and moves the issue to in progress. A slice that needs one not
merged yet adds `--from <branch or commit>`, and its reviews `--base <the same>`.

- **Each test earns its place.** Before writing one, name the one-line mistake in this code that
  only it would catch: a flipped condition, a limit off by one, a dropped field, a missing call.
  No such mistake, no test. The same path with other values is one table test, and a table row
  that repeats a branch already covered is left out. Go through the module's conditions, limits
  and returned fields: each one that decides something has a test that reads the exact result.
  Then look where a one-line mistake is not the risk: the payload the outside service really
  sends, the same event arriving twice or out of order, the other code that reads or writes this
  same data. Assert what comes out, not that a mock was called, unless the call is the outcome.
- **Risk**: first the tests, each criterion with its own, failing for the reason the criterion
  names. Then the code that makes them pass. A pure refactor pins today's
  behaviour instead: its tests pass before and after.
- **A committed test that has to change** is named in the report, with why.
- **A bug** is fixed where it lives, and its test is run red before the fix.
  Grep every caller of the function at fault first, fix
  the shared code once, and name each caller by `file:line` in the report.
- **A screen**, any file under `.browser.screenGlobs`: read `screen.md`, beside this file,
  before the first line, and run `kit design` after the last.
- **The least code that fully meets the spec**: what the repository has, then the platform,
  then an installed dependency, then new code with its test. Never cut validation at a trust
  boundary, data-loss handling, security, accessibility, tests or the repository's structure
  to get there.

`kit gate implement_first_pass`. When a screen changed, on the direct and risk lanes,
`kit screens --probe` opens it in a real browser: fix what this change caused, look at every
shot it lists, use the screen once as `screen.md` says (on the direct lane, while the reader
reads), and run it again until only what was already there is left. A `BLOCK` is one line in the report. Then commit by the repository's
convention: the review reads commits.

## 4. The review, on the direct and risk lanes

1. `kit review` prints the lane, the round and one dispatch; `kit review risk` passes on a
   lane you or the user decided. Send the dispatch as printed, with the request and the whole
   spec. Never tell a reviewer what not to report.
2. Settle every finding before any fix. **Direct**: reproduce each one yourself, with a test
   that fails or one command; what does not reproduce is REFUTED. **Risk**: number them and
   send them all to one `task-funnel:funnel-verifier`, with the worktree and the diff file.
3. REAL is fixed. REFUTED is dropped. PRE-EXISTING is one line in the pull request. REAL and
   SPEC-MANDATED goes to the user, because the spec is wrong. Fix in one pass,
   `kit gate implement_fix_round`, one commit.
4. **Risk lane only**: `kit review risk --since <the sha round 1 read>`, once, on the fix.

`kit review` counts the rounds and refuses one past the lane's cap; only the user buys
another. A fix larger than the original commit means the spec was wrong: say so and stop.

## 5. Ship

1. A clean `git status` and a commit ahead of the base, then `kit gate ship`, then push. A red pre-push hook is fixed at the check that failed, never
   with `--no-verify`.
2. Write the body to a file, under `$CLAUDE_WIP` when it is set, and check it with
   `kit pr-body <file>`: what changed and why; the proof, one table row for each behaviour
   the spec promised, with what you ran and what came back (for a bug its test red before
   the fix and green after, for a screen the request that went out and what the person saw);
   what to check, only what you could not prove, and why; one table row per finding that was
   verified and what was decided; and what was left out with who owns it. A proof you did not
   run is not a row. Fill the
   repository's template. Cut, do not relocate.
3. Open the pull request as a draft, unless the pipeline document says otherwise.
4. `kit board in_review --issue <issue, or 0>`, never `done`. Then, from the main checkout,
   `kit worktree gc --yes`.

Report in at most 600 characters of prose: the link and lane; what changed, in one sentence;
the gates that ran and failed; the review rounds, with findings confirmed and refuted; what
was left out; what needs the user. A gate that stopped you comes first. Never say done
without the gates and the review. Then run `kit context`, and pass on its verdict when it is
not HOLD.
