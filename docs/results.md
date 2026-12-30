# What was measured, and what it does not show

The method and the limits of each number are in [`evidence.md`](evidence.md).

## Against no plugin, and against the last release before the rewrite

The same three tasks, three runs each,
the same model and start. The rules for winning were written before the first run, and 0.28.0 met both:

| Nine runs each, 2026-12-26 | Claude alone | 0.25.0 | **0.28.0** |
| :--- | ---: | ---: | ---: |
| Runs with all 7 steps of the process | 0 | 9 | **9** |
| Hidden checks failed, of 183 | 0 | 0 | **0** |
| Planted bugs its tests caught | 82% | 87% | **89%** |
| US$ a task | 0.50 | 1.48 | **1.29** |
| Seconds a task | 84 | 297 | **218** |

So 0.28.0 keeps the quality of 0.25.0 for 13% less money and 27% less time. Against Claude alone it buys the
process, not better code: a second reader, a draft and a moved card, for 2.6 times the price.
[Task by task](evidence.md#no-plugin-0250-and-0280).

## What each part does

| What you want | What was measured |
| :--- | :--- |
| The process runs without being asked | plain Claude did 4 of the 7 steps in each of nine runs, leaving out the review, the draft and the board, which the test repository's guide does not ask for. With the plugin, 7 of 7 in all nine. A fourth task, on an earlier build, stopped after 1 of 6 steps to ask a question and was not run again |
| The plugin keeps its own rules | 15 of 16 behaviour cases at the top score in every run of 0.28.0, and the sixteenth, urgency against the risk lane, in 5 of 6 ([scores](../evals/README.md#last-scores)) |
| Bugs caught in review | 36 of 41 known bugs in 26 real commits, with a one-paragraph version of this review, against 19 for the last build before the rewrite |
| The right thing gets built | in 30 of 82 risky tasks a separate agent, since removed, found the request or the first draft false before any code. The session that replaced it raised the same facts in 5 of 5 replays |
| Errors stopped before a commit | 94 of 123 failed checks were real errors, 18 of them in shipped code. One red check was read as green and committed |
| Screens that hold up | on 247 pages, the browser probe saw 60 of the 67 pages with low contrast that an external detector flags, and 3 it does not |
| Short pull requests | on one repository 17 of 17 were over the budget while it was only written down; now a hook refuses them |
| Less time and money | 13% cheaper and 27% faster than 0.25.0 over the nine runs above. The file import alone cost 4% more |

## The review

26 real commits from four private repositories, with 41 bugs this plugin's
earlier reviews had already found:

| Reviewer | Known bugs found | US$ a change | Minutes |
| :--- | ---: | ---: | ---: |
| **the shape task-funnel uses now, risk lane** (one reader with the spec, Opus 5.6) | **36 of 41** | 1.31 | 1.6 |
| **the same, direct lane** (Sonnet 5.6) | **36 of 41** | 0.52 | 1.2 |
| the last build before the rewrite, a little ahead of 0.25.0 (five specialised readers, Opus 5.5) | 19 of 41 | 2.69 | 1.7 |
| `/code-review high` (Opus 5.5, without the spec) | 26 of 41 | 1.41 | 4.6 |

One run each, so the same 36 twice is not proof that the two models are equal:
[what a single run does not show](evidence.md#the-review-26-real-changes-measured-on-2026-12-24).
The first two rows are the reader alone, without the verifier or the spec's own cost. The test counts
bugs only: the old readers reported more false documentation (43 claims against 17, not verified).
The reviewer file that ships ran on six of the 26 commits: 16 of 17 known bugs, against 14 for the
paragraph measured above, one run each. Part of it is a newer model. On the same Opus 5.5 the new shape finds 29, and that is a tie with
`/code-review` and with asking Claude for a review in one sentence (24). So the plugin does not
review better than a good request does: it makes that request every time, with the spec, and checks the answer.

## What no test notices

48 past commits of four private projects, each piece undone by itself and the tests run again. Claude read what was listed.

| Pieces undone | Every test still green | A test is missing | Not needed | Fine as it is | False alarm |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 333 | 49 | 20 | 4 | 22 | 3 |

Median 90 seconds a commit, 6 minutes the longest. Of the 9 serious ones, 8 were proven with a test that fails without the
piece, and one was not. The final version was run again on 20 of the 48, with the same lists. What is not listed is not proven safe.

## Fewer tests that catch more

Ten modules of a private project, each just before a later fix, with its test file removed. Claude (Opus 5.6) wrote the
tests again, once with the rule of 0.31.0 and once with the rule that replaces it: name the one-line mistake only this
test would catch, or do not write it. Then one-line mistakes were made in each module (Stryker, texts left out).

| Rule | Mistakes caught | Test blocks | Cases run | Lines of test | US$ a module |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 0.31.0 | 1,519 of 1,686 (90.1%) | 383 | 588 | 5,604 | 1.25 |
| **new** | **1,550 of 1,693 (91.6%)** | **182** | **368** | **4,084** | 1.22 |

The pass rule was written before the first run: more caught, with fewer blocks and fewer lines. On the 1,605 mistakes
possible in both versions of the code it is 90.1% against 92.3%. One run for each rule and module, so the gain in mistakes
caught is small and may move; the cut in tests held in all ten. The new rule did **not** find more of the ten real bugs
fixed later: 2, against 3 with the old one. The task was testing code that already existed, not writing a change.

## What it does not do

- **Safer code than Claude alone: not proven.** On 38 tasks of the SusVibes security benchmark, version
  0.25.0 delivered 24 safe solutions and plain Claude 26, a tie. On our own test tasks plain Claude passed
  every hidden check too.
- **It costs more than no process.** The hardest test task cost US$ 0.68 in 2 minutes with plain Claude and
  US$ 1.88 in 5.5 minutes with the plugin.
- **On small tasks, six lines in the repository's own guide did the same work for less.** Three tasks, three
  runs each: both did every step in 9 of 9 runs and failed none of 183 hidden checks. The six lines cost
  US$ 0.77 a task in 2 minutes, the plugin, then 0.26.2, US$ 1.38 in 5. If your tasks are small, start with
  [the six lines](evidence.md#six-lines-against-the-plugin). What the plugin adds, and this test did not measure, is
  hooks that refuse instead of advise, long and interrupted tasks, and one process for every repository.
