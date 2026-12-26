# task-funnel

[![Version](https://img.shields.io/badge/Version-v0.31.0-blue.svg)](https://github.com/gabrielbsandim/task-funnel/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Give Claude Code a task. Get back a reviewed draft pull request. Nothing merges without you.**

![A recorded run: one task becomes a branch, passes the checks, opens the screen in a browser, gets a review whose finding is reproduced and fixed, and ends as a draft pull request waiting for a person](docs/demo.gif)

| | |
| :--- | :--- |
| **9 of 9** | runs went through all seven steps, from the branch to the draft and the card on the board. Claude alone, asked the same way, did four |
| **36 of 41** | known bugs found by one reader of this shape, in 26 real changes |
| **94 of 123** | times a check failed, it was a real error in the code and not noise |

It costs more than Claude alone: US$ 1.29 a task against 0.50. [Every number, and where it loses](docs/results.md).

## Try it on the branch you are on

```bash
claude plugin marketplace add gabrielbsandim/task-funnel
claude plugin install task-funnel@task-funnel
```

Then, in a Claude Code session inside any git repository:

```bash
/task-funnel:review
```

No configuration, and no file of yours changes. One reader goes through the branch, uncommitted work
included, and Claude reproduces each finding before showing it to you. What does not reproduce is dropped.
Meanwhile it undoes your change piece by piece in a throwaway copy, runs your tests, and names the pieces
no test notices ([how often that was useful](docs/results.md#what-no-test-notices)).

You need Linux or macOS, `git`, `jq` and `python3`.

## Then give it a task

```bash
/task-funnel:setup
/task-funnel:task 575
/task-funnel:task "the export ignores the date filter"
```

It is the development process you would otherwise ask for step by step: a branch in its own
worktree, your real checks, a review in a clean context, a look at the screen in a browser, a short
pull request, the card moved on the board. This part also needs an authenticated `gh`.

The lane depends on what the change can break, not on its size. Your repository names its
own dangerous paths, and a match always wins.

| | trivial | direct | risk |
| :--- | :--- | :--- | :--- |
| For | a copy string, a config value | behaviour: most features and fixes | money, permissions, tenancy, stored data, shared contracts |
| Spec | one line | one line | the premise is checked in the code, the spec is shown, and it stops only for a decision that is yours |
| Tests | the ones it breaks | with the code | written and committed before the code |
| Review | none | one reader, and the session reproduces each finding | one stronger reader, a verifier, and a second look at the fix |
| A changed screen | | opened in a browser, measured and used once | the same |

- **Checks run through one door.** `kit gate` runs your commands and writes a receipt for that exact
  tree. A turn that used the edit tools on code and ran no check is stopped.
- **A finding must survive.** It is reproduced before it is fixed, by the session or, on the risk lane, by a
  second agent that tries to refute it.
- **Nothing is merged unless you ask.** The task ends in a draft pull request.

## Does it work?

The same three tasks, three runs each, the same model and start. The rules for winning were written before
the first run.

| Nine runs each, 2026-12-26 | Claude alone | 0.25.0 | **0.28.0** |
| :--- | ---: | ---: | ---: |
| Runs with all 7 steps of the process | 0 | 9 | **9** |
| Hidden checks failed, of 183 | 0 | 0 | **0** |
| Planted bugs its tests caught | 82% | 87% | **89%** |
| US$ a task | 0.50 | 1.48 | **1.29** |
| Seconds a task | 84 | 297 | **218** |

It buys the process, not better code: plain Claude passed the same hidden checks. The review ties with a good
review request; it makes that request every time, and checks the answer. If your tasks are small,
[six lines in your own guide](docs/evidence.md#six-lines-against-the-plugin) do the same steps for less.

## Configure a repository

`/task-funnel:setup` walks you through it, or by hand:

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

For Antigravity, clone the repository and run `./task-funnel/scripts/kit setup`. It puts `kit`
on your `PATH` and installs the bundle, without `/task-funnel:review`.

## Privacy

No telemetry. Branches and pull requests go to your own remote with your own `gh` login.
`kit consult`, a second opinion from another model family, is off until a repository turns it on; it
then sends that repository's code to Google (`agy`) or the prompt to Fireworks AI. The full list of what the
plugin runs, writes and sends is in
[`docs/reference.md`](docs/reference.md#what-it-runs-writes-and-sends).

## License

[MIT](LICENSE) © Gabriel Sandim
