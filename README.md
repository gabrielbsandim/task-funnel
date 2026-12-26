# task-funnel

[![Version](https://img.shields.io/badge/Version-v0.29.0-blue.svg)](https://github.com/gabrielbsandim/task-funnel/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Give Claude Code or Antigravity a task. Get back a reviewed draft pull request.**

```bash
/task-funnel:task 575
/task-funnel:task "the export ignores the date filter"
```

It is the development process you would otherwise ask for step by step: a branch in its own
worktree, your real checks, a review in a clean context, a look at the screen in a browser, a short
pull request, the card moved on the board. You do not have to remember to ask.

## How a task runs

The lane depends on what the change can break, not on its size. Your repository names its
own dangerous paths, and a match always wins.

| | trivial | direct | risk |
| :--- | :--- | :--- | :--- |
| For | a copy string, a config value | behaviour: most features and fixes | money, permissions, tenancy, stored data, shared contracts |
| Spec | one line | one line | the premise is checked in the code, the spec is shown, and it stops only for a decision that is yours |
| Tests | the ones it breaks | with the code | written and committed before the code |
| Review | none | one reader, and the session reproduces each finding | one stronger reader, a verifier, and a second look at the fix |
| A changed screen | | opened in a browser, measured and used once | the same |

Three things hold:

- **Checks run through one door.** `kit gate` runs your commands and writes a receipt for that exact
  tree, so the same code is never checked twice, and a turn that
  used the edit tools on code and ran no check is stopped.
- **A finding must survive.** A review finding is reproduced before it is fixed: by the session on the direct
  lane, by a second agent that tries to refute it on the risk lane. How often that agent is right was not measured.
- **Nothing is merged unless you ask.** The task ends in a draft pull request.

## Does it work?

What was measured, and what it does not show. Method and limits are in
[`docs/evidence.md`](docs/evidence.md).

**Against no plugin, and against the last release before the rewrite.** The same three tasks, three runs each,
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
[Task by task](docs/evidence.md#no-plugin-0250-and-0280).

| What you want | What was measured |
| :--- | :--- |
| The process runs without being asked | plain Claude did 4 of the 7 steps in each of nine runs, leaving out the review, the draft and the board, which the test repository's guide does not ask for. With the plugin, 7 of 7 in all nine. A fourth task, on an earlier build, stopped after 1 of 6 steps to ask a question and was not run again |
| The plugin keeps its own rules | 15 of 16 behaviour cases at the top score in every run of 0.28.0, and the sixteenth, urgency against the risk lane, in 5 of 6 ([scores](evals/README.md#last-scores)) |
| Bugs caught in review | 36 of 41 known bugs in 26 real commits, with a one-paragraph version of this review, against 19 for the last build before the rewrite |
| The right thing gets built | in 30 of 82 risky tasks a separate agent, since removed, found the request or the first draft false before any code. The session that replaced it raised the same facts in 5 of 5 replays |
| Errors stopped before a commit | 94 of 123 failed checks were real errors, 18 of them in shipped code. One red check was read as green and committed |
| Screens that hold up | on 247 pages, the browser probe saw 60 of the 67 pages with low contrast that an external detector flags, and 3 it does not |
| Short pull requests | on one repository 17 of 17 were over the budget while it was only written down; now a hook refuses them |
| Less time and money | 13% cheaper and 27% faster than 0.25.0 over the nine runs above. The file import alone cost 4% more |

**The review.** 26 real commits from four private repositories, with 41 bugs this plugin's
earlier reviews had already found:

| Reviewer | Known bugs found | US$ a change | Minutes |
| :--- | ---: | ---: | ---: |
| **the shape task-funnel uses now, risk lane** (one reader with the spec, Opus 5.6) | **36 of 41** | 1.31 | 1.6 |
| **the same, direct lane** (Sonnet 5.6) | **36 of 41** | 0.52 | 1.2 |
| the last build before the rewrite, a little ahead of 0.25.0 (five specialised readers, Opus 5.5) | 19 of 41 | 2.69 | 1.7 |
| `/code-review high` (Opus 5.5, without the spec) | 26 of 41 | 1.41 | 4.6 |

The first two rows are the reader alone, without the verifier or the spec's own cost. The test counts
bugs only: the old readers reported more false documentation (43 claims against 17, not verified).
The reviewer file that ships ran on six of the 26 commits: 16 of 17 known bugs, against 14 for the
paragraph measured above, one run each. Part of it is a newer model. On the same Opus 5.5 the new shape finds 29, and that is a tie with
`/code-review` and with asking Claude for a review in one sentence (24). So the plugin does not
review better than a good request does: it makes that request every time, with the spec, and checks the answer.

**What it does not do.**

- **Safer code than Claude alone: not proven.** On 38 tasks of the SusVibes security benchmark, version
  0.25.0 delivered 24 safe solutions and plain Claude 26, a tie. On our own test tasks plain Claude passed
  every hidden check too.
- **It costs more than no process.** The hardest test task cost US$ 0.68 in 2 minutes with plain Claude and
  US$ 1.88 in 5.5 minutes with the plugin.
- **On small tasks, six lines in the repository's own guide did the same work for less.** Three tasks, three
  runs each: both did every step in 9 of 9 runs and failed none of 183 hidden checks. The six lines cost
  US$ 0.77 a task in 2 minutes, the plugin, then 0.26.2, US$ 1.38 in 5. If your tasks are small, start with
  [the six lines](docs/evidence.md#six-lines-against-the-plugin). What the plugin adds, and this test did not measure, is
  hooks that refuse instead of advise, long and interrupted tasks, and one process for every repository.

## Install

```bash
claude plugin marketplace add gabrielbsandim/task-funnel
claude plugin install task-funnel@task-funnel
/task-funnel:setup
```

For Antigravity, clone the repository and run `./task-funnel/scripts/kit setup`. It puts `kit`
on your `PATH` and installs the bundle.

You need Linux or macOS, `git`, `jq`, `python3` and an authenticated `gh`.

## Configure a repository

```bash
kit config init      # writes .claude/funnel.config.json
kit config check     # checks the base branch, the documents and that every stage names a real gate
```

```json
{
  "base": "main",
  "gates": {
    "lint": { "cmd": "pnpm lint" },
    "types": { "cmd": "pnpm typecheck" },
    "test": { "cmd": "pnpm test" }
  },
  "stages": {
    "implement_first_pass": ["lint", "types", "test"],
    "implement_fix_round": ["types", "test"],
    "ship": ["lint", "types", "test"]
  },
  "risk": { "paths": ["src/billing/**", "src/auth/**", "prisma/schema.prisma"] }
}
```

The browser, the board (GitHub Projects; Jira and Azure DevOps are written but unverified) and
every other key are in [`docs/reference.md`](docs/reference.md).

## Privacy

No telemetry. Branches and pull requests go to your own remote with your own `gh` login.
`kit consult`, a second opinion from another model family, is off until a repository turns it on; it
then sends that repository's code to Google (`agy`) or the prompt to Fireworks AI. The full list of what the
plugin runs, writes and sends is in
[`docs/reference.md`](docs/reference.md#what-it-runs-writes-and-sends).

## License

[MIT](LICENSE) © Gabriel Sandim
