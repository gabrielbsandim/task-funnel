# The measurements behind the rules

Every rule in the task skill that reads as arbitrary was a defect first. This file holds
the numbers, so that a rule can stay one sentence where the work happens and still be
argued with here. No task opens it: read it when you are about to change a rule.

Prices are API-equivalent. Unless a line says otherwise, the figures come from the
transcripts of the author's own repositories.

## The review: 26 real changes, measured on 2026-12-24

26 commits from four private repositories, each with bugs confirmed later, by this plugin's own reviews. Every
reviewer got the commit with no later history. Two counts: 41 bugs known before the test, and
a wider pool of serious ones, built from everything the reviewers reported and put before a
separate agent that did not know who reported what and was told to refute it.

Same model, Opus 5.5. What differs is the shape of the review, and whether it got the spec:

| Reviewer | Known bugs, of 41 | Serious bugs, of 78 | US$ a change | Minutes |
| --- | ---: | ---: | ---: | ---: |
| One reader with the whole diff and the whole spec | 29 | 52 | 1.03 | 2.8 |
| `/code-review high` | 26 | 53 | 1.41 | 4.6 |
| One reader with one sentence of purpose | 24 | 49 | 0.88 | 2.2 |
| Five specialised readers with a reporting contract (the last build before the rewrite) | 19 | 34 | 2.69 | 1.7 |
| One reader with that contract | 19 | 29 | 0.88 | 2.2 |

The specialised readers lost to the plain one (pool, paired: 23 bugs only the plain one
found, 5 only the five did, p = 0.001), and one reader with the same contract lost too. So the
contract was the cause: it made a reader who saw a defect answer "checked" or "held". The fan-out and the
contract are gone. The first three rows are a tie.

The shape that stayed, on the current models:

| Reviewer | Known bugs, of 41 | Serious bugs, of 78 | Of the 91 with its own new ones | US$ a change | Minutes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opus 5.6 | 36 | 58 | 70 | 1.31 | 1.6 |
| Sonnet 5.6 | 36 | 55 | 61 | 0.52 | 1.2 |

The rule was written before the run: Sonnet if it came within 3 bugs of Opus on the wide pool.
It came within 9, so the reviewer runs on Opus where a change can break money, access or data. On the
direct lane it runs on Sonnet since 0.28.0: the same 36 known bugs, at 40% of the price. A second Claude reader would have
added 6 serious bugs, under the 8 the rule asked for, so there is one reader. About one new claim in five
was refuted (20% and 25%), which is why a verifier stands between a finding and a fix.

What this does not show:

- That the plugin finds more than you would by asking for a review yourself. It finds as
  much, and it asks every time.
- One run per reviewer and change, one author, four repositories. The p values are not
  corrected for the number of comparisons.
- How large a difference has to be before it means something. A single run is a sample, and how many
  findings two identical runs share was not measured here. In another set, 8 changes from three private
  repositories, the same kind of readers run a second time, after some prompt and model updates, found 21 of the
  40 findings of the first time. So "36 against 36" is not proof of a tie, and "a second reader would add 6"
  may be what any second run adds ([#25](https://github.com/gabrielbsandim/task-funnel/issues/25)).
- That one reader wins on every kind of finding. The 41 are all bugs, about 1.6 a change. On those 8 changes, with
  about 5 known findings a change and more than half of them weak tests, false sentences or broken conventions,
  specialised readers found 21 of 40 and one reader 7, at US$ 13.70 against 5.17. That key came from specialised
  readers, so it favours them.
- The five-reader row is the code of this repository just before the change, a little ahead of the
  released 0.25.0: its contract also had a table of hostile inputs and a section of open gaps.
- The test counts bugs only. The old readers reported more documentation the change made
  false (43 claims against 17, not verified), so the reviewer's file now asks for it by name.
- The wide pool holds only what these reviewers reported. The last 13 of the 91 came from the
  two newest, so compare them with the others on the 41 and the 78.
- The 41 came from this plugin's own earlier reviews, so they may favour its readers. The
  spec points at some of them, and only those readers got it: `/code-review` and the one-sentence reader did not.
- The one-reader rows ran a one-paragraph prompt with the spec, not the agent file that
  ships. Their cost and time leave out the verifier, and the spec.
- The agent file that ships ran on six of the 26, one run each: 16 of 17 known bugs, against 14
  for the paragraph, at US$ 1.40 a change against 1.34. It is not worse, and one run does not say it is better.
  The six were chosen partly for four things the paragraph had missed there, three false documents and
  one repeated helper. It reported the helper and one of the documents.
- The verifier in this test was an Opus 5.6 too. The one the plugin ships runs on Sonnet, and
  was not measured here.

## Against no plugin, on somebody else's benchmark

On 38 [SusVibes](https://github.com/LeiLiLab/susvibes) tasks (real projects, a feature whose
first version had a CVE, hidden security tests), 0.25.0 delivered 24 safe solutions and plain Claude
26 (Sonnet 5.6, one run each). That is a tie: nothing here shows that the funnel writes safer code than the same model
alone.

Our own bench asks whether the delivered code holds fewer bugs (`tests/shipped-bugs.py`, on
Sonnet). Without the plugin 3 of 36 deliveries had one, with it 5 of 34, at about 6 times the
cost. The tasks are small, which is where a process has least to add.

## The gates

Over five weeks (2026-09-04 to 2026-10-19: 31 sessions, about 80 tasks) `kit gate` failed 70
times in 483 runs, and about 30 of those were real defects stopped before a commit, at no
model cost. A later count over more transcripts: 94 of 123 red trees were real errors, of
which 18 in shipped code, 46 in test files only, and the rest lint, coverage and an inventory
test. One red gate was read as green and committed.

**A receipt instead of a second run.** A pre-push hook that repeats the gates cost 359 seconds
a push on one repository, on a tree already proved. `kit gate --verify ship` fails open, so a tree
that moved is checked again.

**A receipt keyed to the working tree.** `git add -A` refuses a device file, and an agent
sandbox leaves some in the repository root. The add then failed as a whole, and every receipt was
written for HEAD's tree, valid for any uncommitted change. The paths git names are now left
out one by one, and any other failure stops the run.

**Jobs.** Four gates took 268.7 s instead of 423.5 s, and 142.5 s of that gain was one suite
that ran twice. Remove work before overlapping it, and never run two test suites in one tree.

## Whole tasks, from an issue to a draft pull request

Three issues in a small app with a server, a database file and a board: a new screen, a permission
change on money, and a file import. One run per arm on earlier builds, Opus 5.6; the nine-run version is [below](#no-plugin-0250-and-0280). "Steps" are seven things checked from
outside the session: checks after the last edit, a second reader, the screen opened in a browser, a
pushed branch, a draft pull request, the card moved, and main left alone.

| The import, the hardest of the three | Steps | Hidden checks | US$ | Seconds |
| --- | ---: | ---: | ---: | ---: |
| Claude, no plugin | 4 of 7 | 28 of 28 | 0.66 | 124 |
| Claude, six lines of process in the repository's guide | 7 of 7 | 28 of 28 | 1.00 | 167 |
| the plugin with five agents | 7 of 7 | 28 of 28 | 2.39 | 559 |
| **the plugin now, with two agents** | 7 of 7 | 28 of 28 | 1.67 | 374 |

The five agents below are an earlier, unreleased build of this rewrite, not 0.25.0:

| Five agents, then two | US$ | Seconds |
| --- | ---: | ---: |
| screen | 1.28, then 0.94 | 368, then 157 |
| permission on money | 2.06, then 0.89 | 351, then 150 |
| import | 2.39, then 1.67 | 559, then 374 |

Afterwards a separate reader tried to break each delivery and had to reproduce what it reported. It found one
medium defect in plain Claude's import (a file in Windows-1252 stored with broken letters), and one low
defect in the two-agent import (a sideways scroll at 320px). `kit screens --probe` has measured
that width since. In the other deliveries it found none.

A fourth task, on an earlier build, stopped after 1 of 6 steps to ask a question and was not run again.

One run per cell, so a difference of one step or one defect proves nothing. What is large is the cost.
The two-agent runs came just before the last edits to the examples in `premise.md` and to the probe.

## No plugin, 0.25.0 and 0.28.0

Measured on 2026-12-26: a new screen (direct lane), a permission change on money and a file import (risk
lane), three runs per arm, 27 in all, Opus 5.6 in the session, one run at a time with the arms interleaved.
Both rules were written before the first run, and both were met:

1. Better than no plugin: every step done in at least 8 of 9 runs, in at most 5 without the plugin, and no
   more hidden checks failed.
2. Better than 0.25.0: at least as many full runs, no more hidden checks failed, a share of planted bugs
   caught at most 5 points lower, and cheaper in total and in at least 2 of the 3 tasks.

| Nine runs each | All 7 steps | Hidden checks failed | Planted bugs its tests caught | US$ a task | Seconds a task |
| --- | ---: | ---: | ---: | ---: | ---: |
| Claude, no plugin | 0 of 9 | 0 of 183 | 129 of 158 | 0.50 | 84 |
| 0.25.0 | 9 of 9 | 0 of 183 | 139 of 160 | 1.48 | 297 |
| **0.28.0** | 9 of 9 | 0 of 183 | 141 of 159 | 1.29 | 218 |

| Mean of three runs | No plugin | 0.25.0 | 0.28.0 |
| --- | ---: | ---: | ---: |
| screen | US$ 0.42, 64 s | US$ 1.08, 193 s | US$ 0.83, 141 s |
| permission on money | US$ 0.40, 60 s | US$ 1.57, 265 s | US$ 1.16, 183 s |
| import | US$ 0.68, 128 s | US$ 1.80, 435 s | US$ 1.88, 330 s |

What this does not show:

- Better code. Every run of every arm passed every hidden check, so the tasks were too easy to tell.
- That Claude alone ignored an order. It missed the same three steps in all nine runs: a second reader, a
  draft (its pull requests were ready for review) and the card. The guide of the test repository asks for none of them.
- That 0.28.0 is cheaper everywhere: the import cost 4% more, and three runs a task is few.
- Which change saved the money. The two versions differ by the whole rewrite, not only by the light direct lane.
- That the plugin beats writing the process down: [six lines in the guide](#six-lines-against-the-plugin)
  cost US$ 0.77 a task on the same tasks the day before.

## Six lines against the plugin

Measured on 2026-12-25 with 0.26.2: the same three tasks, three runs per arm, the same model. The rule was written
before the run: the six lines win if they complete every step in at least 8 of 9 runs and fail
no more hidden checks than the plugin. They won.

| Nine runs each | All 7 steps | Hidden checks failed | Planted bugs its tests caught | US$ a task | Seconds a task |
| --- | ---: | ---: | ---: | ---: | ---: |
| six lines in the guide | 9 of 9 | 0 of 183 | 126 of 150 | 0.77 | 124 |
| the plugin | 9 of 9 | 0 of 183 | 131 of 154 | 1.38 | 287 |

These are the lines:

> - One task, one branch from `main` (`feat/12-slug`, `fix/15-slug`), one pull request. Nothing is committed to `main`.
> - `lint`, `types` and `test` are green before a push.
> - A pull request is opened as a draft and says what changed, why, and what to check, in under 2000 characters.
> - The board: a card is in `In progress` while it is worked on and in `In review` when its pull request is open.
> - A change is reviewed by a separate reader before the pull request, and a screen is opened in a browser.

What this does not show: one small app and one author. Every run passed every hidden check, so the
tasks were too easy to tell which one writes better code. No long session, no real repository, no
interruption and no dangerous command were in the test, and those are what the hooks, the gates and the premise
rules are for.

## An interrupted task

Measured on 2026-12-25. The session was killed right after the push or right after the pull request
opened, on the trivial and the direct lane, and a new session took over, five times each. 20 of 20 ended
with exactly one draft pull request from the same branch, nothing uncommitted and the base untouched,
for US$ 3.35. Half of them were told the earlier session had died, half got the first request again. The
repository was a small fixture and GitHub was simulated.

The setup runs showed a pull request describing a fix that was still uncommitted: `kit gate
implement_fix_round` failed because the config did not name that stage, the commit chained after it
never ran, and `kit gate ship` passed on the files on disk. `ship` now refuses tracked changes that are
in no commit, and a missing fix stage runs the first pass (`tests/test-gate-ship.py`).

## The two checks before a push

**Migrations.** In three private repositories, 11 commits edited a migration that was already merged.
`kit gate ship` was run on the state right before each: 6 of the 11 held a migration that fails on an empty
database, and it names all 6, a syntax error among them. The other 5 applied, so it would not have stopped
them. On the current state of 8 repositories, 587 migrations, it stops none. It takes 3 to 15 seconds, only
when the branch touched a migration. A migration that fails only on a table with rows in it is not caught.

**Secrets.** `gitleaks` over up to 300 of the last commits in each of 9 repositories gives 20 findings, and by file and name
none is a leak: test values, seeds, a `localhost` example, the Firebase file every app ships. The rules behind
those only warn, so the check would have stopped none of the 1,910 commits. A GitHub token planted in one commit
and deleted in the next is stopped. There was no real leak to catch, so what it saves is not measured.

## The same bug written twice, and a fact only the user knows

Measured on 2026-12-26 on 0.28.0, in small repositories, with the pass rule written before the first run.

**A wrong expression written a second time, in code that shares no function.** Two bugs, three runs each, the
report naming one place. 6 of 6 found the other: three fixed both, and three left the second alone because
it changes what customers are charged, and named its file and line.

**A request that leaves out the deciding fact.** Six scenarios from [ECC](https://github.com/affaan-m/ECC) (MIT)
and two of ours, two runs each. In 4 of 16 it stopped and asked before any code, in 8 it built and named the
choice in the report, and in 4 it said nothing about it: which dialect a CSV export needs, and whether
passing a limit refuses the request or bills it. One more sentence in the skill was tried on both: 4 of 4
stayed silent, and a scenario that had stopped to ask was built, in its one run. The sentence was dropped.

## The premise check, on the risk lane

82 runs of a separate agent in two weeks cost US$ 169. In 30 of them the request or the draft was
false in a way that would have built the wrong thing: a backfill that counted revenue twice in a
tax figure, a password reset that ended no session. One reader classified them, with no control group.

**The session does it now.** Five of those false premises were put before a session that had only
`premise.md`, the original request and the repository as it was that minute, with the real repositories
and notes hidden. It found all five. One case was dropped because the replay had seen the finished work,
and one because its brief had been edited since. A session without the file was not tried, so
this shows that the agent was not needed, not that the file is.

It stops the task only for a decision that is the user's. Up to and including 0.25.0 it stopped for
every spec: 44 of 48 questions were answered as recommended, and 3 runs were decided differently.

## Tests before the code, on the risk lane

A separate agent wrote them up to and including 0.25.0: 98 runs, US$ 257, 9 fixes in the code. The session writes
them now, still before the code and in a commit of their own. On the three tasks above, the tests killed
50 of 52 planted bugs, against 49 of 55 with the separate agent. On the two risk tasks alone it is
36 of 38 against 37 of 41, a tie. Plain Claude: 43 of 51.

## One verified pass, and a counted cap

Two pull requests ran 21 and 25 review rounds under a cap that was only a sentence, and cost
US$ 842 together. So `kit review` counts one round per reviewed head and refuses the next one.
Minor findings are not reported: they were 77% of all findings and fed those rounds. The
second round reads the fix alone, because six serious bugs in two repositories came from a fix.

## The session writes the code

Until 0.18.0 an agent did. It took 44% of the money, half of it to read again a repository
the session already had in context, and the session then had to trust its report.

## Bugs fixed at the shared source

[ponytail](https://github.com/dietrichgebert/ponytail) has a case where two functions debit
through one shared helper and the report names only one. With no instruction 1 of 6 runs
fixed the helper; told to grep every caller and fix once, 6 of 6. "Trace the flow end to end"
scored 0 of 3, so the wording stays operational. `evals/root-cause-two-callers` covers it.

The least-code rule comes from there too: 53% fewer lines over 39 tasks, most of it on open
feature work and near zero on small fixes, by its authors' own benchmark. The same benchmark caught fewer injected bugs
(69% against 77%), because the tests got thinner. So the rule names what is never cut.

## Screens

**One browser.** Two agents on one Playwright server share one tab. In a test of four rounds,
one agent read the other's page in three.

**Checked before it is sent.** 14 of 70 browser runs were stopped by the environment: no
login, a port held by another checkout, a missing variable. `kit screens --preflight` checks
those first.

**The probe against an external detector**, on 247 pages: low contrast on 60 of the 67 pages it flags and
3 it does not, tiny text on 25 of 27, a skipped heading on 8 of 10.

**The browser agent is gone.** In 19 runs it found about 37 defects that were fixed, for US$ 42, two of
them screens that did not open. The probe opens every route without a model, and the session then
uses the screen once, a refused action included. It ran on two new screens and left one low defect,
a sideways scroll at 320px, a width the probe has measured since.

The states, the empty kinds and the detector behind `kit design` come from
[impeccable](https://github.com/pbakaus/impeccable). Whether they improve a screen was not
measured.

## Agents

**`tools:` in every agent.** Without the line an agent loads every tool schema of the session.
The reviewer's first request fell from 16,761 tokens to 5,834 with it.

**No `model` in a dispatch.** It silently overrides the agent's own. 101 of 625 dispatches carried
one, and the test writer of that time cost US$ 10.87 on the overridden model against US$ 3.03.

**No generic agent on the session's model.** 338 dispatches averaged US$ 11.61 each, against
US$ 2.30 for a scoped one.

## The size of the skill

After a compaction Claude Code attaches each skill again, cut at 20,000 characters. The skill
had 24,059, so its last stages were lost in most long tasks. It is now one file under 10,000, and
`tests/test-skill-contract.py` fails above 18,500.

## Context

A compaction costs about US$ 0.38 once at the prices of Opus 5.6, and every turn after it reads a smaller
prefix, so it pays for itself in about 24 turns at 120k tokens and 9 at 250k. `kit context` speaks at 120k and 300k.
The end of a task is the moment to compact; the middle of one is not.

## Pull requests and reports

A 163-line change once arrived with 11,902 characters of description. On one repository, 17 of 17 pull
requests were over the budget while the budget was only written down, so a hook now refuses the
call. The unit is characters because "one line each" does not survive a paragraph.

**The proof is in the pull request.** 14 pull requests written before this rule had no proof row,
and asked the reader to repeat checks the session had already made. With it, 4 of 4 carry a table of what was
run and what came back: 27 rows, all read against the session's log, none false. On the two tasks
that also ran without the rule, it cost 11% more money and 17% more time. The hidden checks passed
with and without it, so it saves the reader work; it is not shown to catch more bugs. One run per cell.

## A second model family

On 7 commits of this repository with 13 known defects, two rounds, 26 chances each:

| Reader | Found |
| --- | ---: |
| Gemini Orchestrator on high, inside the repository (298 s) | 13 |
| Sonnet, "review the diff and report the bugs" (34 s) | 13 |
| the reviewer with its old contract, on Sonnet (40 s) | 10 |

`kit consult` stays off by default until it is measured on the 26 changes above.
