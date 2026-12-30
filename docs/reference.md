# task-funnel reference

Everything the [README](../README.md) leaves out. The measurements behind the rules are in
[evidence.md](evidence.md).

## What it runs, writes and sends

Nothing is sent to the author or to any third party, and there is no telemetry.
Everything below happens because a skill or command you ran asked for it, except the
registered [hooks](#hooks). Those never touch the network, and only `wip` writes anything.

- **Runs on your machine:** `git`, `jq` and `python3`; the gate commands your
  `.claude/funnel.config.json` names, which are yours; `gh`, and `az` when the board is Azure DevOps.
  Before a push, `gitleaks` when you have it, and `docker` when the branch touched a Prisma migration:
  a throwaway Postgres with no network, from an image already on the machine.
- **Sends, and where:** branches pushed to your repository's remote. Pull requests,
  comments, issue assignment and board moves go to GitHub through `gh`, with your own
  `gh` login. For a Jira board, `kit board` calls the `baseUrl` in
  `.claude/board.json` at `/rest/api/3`, with `JIRA_EMAIL` and `JIRA_API_TOKEN` read
  from your environment. Those two values go to that URL and nowhere else, and are
  never written to a file. For an Azure DevOps board, `az` updates the work item with your own login.
- **Opens in a browser:** when a change touched a screen, `kit screens --probe` opens your app's
  routes in a local Chrome or Chromium, and the session uses the screen once through the
  Playwright MCP server, if you have it installed.
- **Writes outside the repository:** `kit setup` links `kit` into `~/.local/bin` and
  prints an `export PATH` line without running it. `/task-funnel:setup` adds that
  line to your shell profile only after naming the file. Worktrees go next to the
  repository, `../{repo}-{issue}` by default. `kit setup` also installs the Antigravity bundle
  when `agy` is on `PATH`. The `wip` hook keeps a folder per repository in `~/.local/state/wip`
  and **deletes a topic in it 7 days after its last read or write**.
- **Writes inside the git directory:** gate receipts in `.git/claude-kit/receipts`,
  and the diff under review and the per-branch round count in `.git/claude-kit/review`.
- **Writes your settings only when you run it:** `kit env-access open|guarded` writes
  one `env` key into the repository's `.claude/settings.local.json`.
- **Reads outside the repository:** `kit usage` and `kit context` read this
  machine's Claude Code transcripts under `~/.claude/projects/` and Antigravity
  transcripts under `~/.gemini/antigravity*/brain/` to count tokens, locally.
- **Optional cross-model advisor, off by default:** the task skill calls `kit consult ask`
  only where the repo config sets `consult.enabled: true`. With the local `agy` CLI the
  advisor runs inside the repository in read-only plan mode, so **any file in it can be
  read by Google's models, and it can search the web**. `--no-repo` limits it to the text
  of the prompt. The other provider is the Fireworks AI Anthropic-compatible endpoint
  (`FIREWORKS_API_KEY` or `KIT_FIREWORKS_API_KEY`), which gets only that text. Of your environment `agy` receives only what it needs to run, connect
  and sign in, never the session's other tokens. It writes
  optional local JSONL telemetry to `~/.claude/task-funnel/consult-telemetry.jsonl`
  (override with `--log` or disable with `--no-log`), and exits 3 cleanly when neither
  provider is configured.
- **Only if you opt in:** the extra hooks under [Hooks](#hooks) are copied into
  `~/.claude/hooks/` and registered in your settings by you, never by the plugin.
  `plugin-freshness` runs `claude plugin update` at most once every 6 hours.

## Configure a repo

The funnel knows nothing about your stack. Everything it runs comes from one file.

```sh
kit config init      # writes .claude/funnel.config.json
kit config check     # validates it against this repo
kit board --discover # prints the board ids to paste into .claude/board.json
```

Four keys are worth your attention; the rest have workable defaults.

| Key | What it decides |
| --- | --- |
| `base` | the branch every diff and every worktree starts from |
| `gates` | your real commands, and `stages` groups them per funnel stage. A gate that needs an environment says so in its `cmd` (`NODE_OPTIONS=... npx tsc`), and a guard then refuses the bare tool |
| `risk.paths` | the files whose change puts a task on the risk lane: money, permission, tenancy, schema |
| `reviewGuide` | one document every reviewer reads first: what review keeps finding in this repository |

`lanes.direct.maxRounds` is 1 and `maxRounds` is 2 unless you set them. `slices.all`
replaces what the review diffs, which is the branch against its base by default. Lock
files, `generated/` folders and files marked `linguist-generated` are always left out, and
`kit review` names the ones that changed. A branch
once reviewed on the risk lane stays on it. In `risk.paths`, `*` crosses folders, so
`src/billing/*` and `src/billing/**` mean the same.

`kit config check` fails on a gate that does not exist, a base branch with no remote, a
document the config names but the repo lacks, and a stage where one gate's command is another's, alone or plus a flag. It
names the keys nothing reads any more (`lenses`, whose documents belong in `reviewGuide`, `effort`, `reviewModel`, `lane`,
`maxParallelAgents`, `flaky`), which are accepted so that an old config stays valid.

## Commands

| Command | What it does |
| --- | --- |
| `kit worktree add/rm/gc` | `add` creates the branch and worktree from the config, runs its setup and moves the issue to in progress. `--from <branch or commit>` stacks it on work not merged yet, and a second slice of one issue gets its own folder. `gc` removes only what it can prove is finished, drops the record of a folder somebody deleted, and says why it kept the rest. |
| `kit lane [file...]` | `risk` when a file matches `risk.paths`, with the match; `direct` otherwise. With no files it reads the branch's diff. |
| `kit gate <stage>` | runs the stage's gates. `ship` refuses while a tracked file has uncommitted changes, before the gates or left by one of them, because the push would not send them, and names up to 10 forgotten new files. It also prints, without stopping, each line of the branch that switches a check off, lowers a coverage limit or drops a gate from the ship stage. Then it scans every commit of the branch with `gitleaks`: a provider's key stops it, a line that only looks like one is named, and a value that is no secret goes in `.gitleaksignore`. When the branch touched a Prisma migration on PostgreSQL, it applies all of them to an empty database and stops if one of the branch's own fails; an edit to a migration already on the base is named. A receipt keyed by the working tree's SHA means the same code is never checked twice, the pre-push hook included: `kit gate --verify ship >/dev/null 2>&1 && exit 0` at its top. `gateJobs` runs independent gates at once, `exclusive` keeps one alone, and `covers` names the gates another one proves. |
| `kit review` | the one review dispatch, with the diff in a file. It takes the lane from `risk.paths`, reads a stacked slice alone with `--base <its parent>`, counts one round per reviewed head, and exits 3 past the lane's cap; only `--reset-rounds` clears the count. Two pull requests once ran 21 and 25 rounds under a cap that was only written down. |
| `kit review --here [commit]` | the same reader on the branch as it stands, for `/task-funnel:review`: uncommitted lines are in the diff, new files are named, no config is needed and no round is counted. It starts where the branch left its base, or at the commit you name, and writes only the diff, under `.git`. |
| `kit unnoticed [commit]` | undoes the branch one piece at a time in a throwaway copy, uncommitted work included, runs the tests, and names the pieces no test notices. `/task-funnel:review` starts it in the background as `--here`, which takes no command and writes no file, and reads each piece it lists. It finds vitest, jest and pytest by itself, else runs the config's `gates.test.cmd` or `npm test`, and takes any other runner as `--test "<command>"`, which has to be green to begin with. `.env*` files and links that leave the repository never reach the copy, so tests that need them count as already failing. A test that fails now and then can count as noticing a piece it never read. `--minutes` (10) and `--pieces` (40) bound it, and what was not asked is named. |
| `kit screens` | the routes that reach a changed screen, by walking the import graph to the router entry. `--probe` brings the app up, opens them in a real browser at every viewport and prints what is measurably wrong, with screenshots; `--route /x` does that for one route. `--preflight` says whether the screens can be opened here. |
| `kit design` | interface defects a static read catches in the lines the branch adds: gradient text, side tabs, bounce easing, tiny text, tight leading, wide tracking, a value a hair off a `ui.tokens` token, a missing `alt`, an outline removed with no `:focus-visible`, motion with no `prefers-reduced-motion`. `design-ignore: <rule> who decided: <evidence>` silences one rule, and an ignore without evidence is itself a finding. |
| `kit comments` | comments that narrate, run past `comments.maxLines`, or carry a ticket, a date or a count, in added lines only. |
| `kit ratchet --config F` | ESLint violations the branch adds and the base did not have, so a strict rule set can start on an old repository. |
| `kit pr-body <file>` | refuses a body over 2000 characters of prose, or 600 in one section, with 10% of slack on the section, the same the `pr-body-gate` hook gives. Tables, the template and code blocks are free. |
| `kit board <status> --issue N` | moves the card, behind one port with three adapters. |
| `kit issues related/orphans/tree` | the same work already on the board, an issue with no parent, an epic with its children. |
| `kit context` | how full this session is and whether to compact: HOLD below 120k tokens, AT THE NEXT BOUNDARY to 300k, NOW above it, LATE below 15% of the window free. |
| `kit usage` | what the main loop and each agent spent, by stage, session or branch, at each model's own rate. |
| `kit version`, `kit reload` | whether a session runs an old copy of this plugin, and the update that fixes it. |
| `kit consult [status\|ask]` | a second opinion from another model family, through the local `agy` CLI or Fireworks AI. Exits 3 with the reason when neither can be used. With `consult.enabled`, `kit review` prints the command on a first round. |
| `kit env-access [open\|guarded]` | whether the agent may read this repository's `.env*`. Only you can open it. |
| `kit compact-loss` | how many of your long messages the compaction summaries kept whole. |
| `kit eval-delta`, `kit eval-control` | the eval score with the plugin minus the score without it, or minus five lines of rules. |
| `kit export-antigravity` | builds or installs the Antigravity bundle from this same source tree. |
| `kit doctor`, `kit setup` | what this machine is missing, and `kit` on PATH. |

## Agents

| Agent | Lane | What it returns | Model | On Antigravity |
| --- | --- | --- | --- | --- |
| `funnel-reviewer` | direct, risk | the bugs in the change, each with an input and the wrong result | sonnet on direct, opus on risk | pro |
| `funnel-verifier` | risk | REAL or REFUTED for every finding | sonnet | flash |

The reviewer's model was measured: [evidence.md](evidence.md).

Each agent's model is the alias in its own file, so a new release of a model is used
the day it arrives. The only model written into a dispatch is the one `kit review` prints on the direct lane. Every agent declares its
`tools:`, because without the line it loads every tool schema the session has: 16,761 tokens in
the reviewer's first request, against 5,834. Neither has an edit tool or can
dispatch another agent: the session checks the premise and writes the spec, the tests
and the code.

## Screens

On every lane, a change that touches a file under `browser.screenGlobs` reads
`skills/task/screen.md` before writing it: the sibling screen and house components to
reuse, tokens instead of literals, the states a screen owes its user, and the copy
rules. `kit design` then scans the added lines for what a static read can decide.

On the direct and risk lanes, when `browser.enabled` is true, the session then runs
`kit screens --probe` before the commit. It needs node 22 and a Chrome or Chromium, uses no
model, and measures each route at every viewport: contrast, cut and tiny text, text that
never appears or sits under something opaque, elements past the edge, sideways scroll (at 320px too), targets under 24px, broken images, skipped headings, controls with
no accessible name, focus that shows nothing, page errors and failed requests. It also answers
the page's own JSON requests with nothing yet, with an error and with an empty list, and says
when the screen crashes, goes blank or says nothing. The session fixes what the change caused
and reads the screenshots.

Then it uses the screen once, in one script: the main action, the same action refused by the
server, and the keyboard alone, Escape while the request is in flight included.

```jsonc
"browser": {
  "enabled": true,
  "baseUrl": "http://localhost:3000",
  "start": "npm run dev",           // the funnel brings the app up and polls it
  "appDir": "src/app",              // how an entry file becomes a URL
  "routeParams": { "id": "sup-1" }, // a real value per dynamic segment
  "viewports": [{ "name": "mobile", "width": 390, "height": 844 }],
  "uxDocs": ["docs/frontend.md"]    // read before a screen is written
}
```

**Credentials are environment variable names, never values.** An `auth` object
with `userEnv` and `passEnv` names the variables that hold a test login for the
local app. `kit config check` fails on what cannot be a variable name. Use a throwaway login.

Two sessions must not drive the Playwright MCP server at once: they share one tab.

## Boards

The funnel knows the words `in_progress` and `in_review` and nothing about any
tracker. It reads `.claude/board.json` and calls one adapter.

| Provider | State |
| --- | --- |
| `github-projects-v2` | verified end to end. Needs the `project` scope |
| `jira` | written from the API contract, unverified |
| `azure-devops` | written from the API contract, unverified |
| `none` | no-op with a message |

In progress is written by `kit worktree add` itself, the first
instant at which another cycle must not pick the task up, and it **assigns** the
issue if it has no assignee, because a card in progress with no owner is the same
stale claim the column exists to prevent. In review is written once the pull
request URL exists. Never done: nothing is merged unless you ask.

## Hooks

Eight are registered, each protecting a property the funnel depends on:

- **`env-guard`** blocks the usual shell readers (`cat`, `grep`, `sed`, `jq`, `source` and
  others) and a `<` redirect on a secret-bearing file. It reads what the shell runs, so a
  commit message, a heredoc or a search pattern naming the file passes. It is a net, not a
  wall: an interpreter one-liner that opens the file is not caught. A permission rule on
  file reads does not cover `cat`, `grep` or `source`, and that is the path a real leak
  took. It covers `.env*`
  and, since 0.9.2, `.claude.json` and `.mcp.json`: both hold an `env` block per
  MCP server, which is where a token lands when a server is registered with
  an `--env` flag, and a real HubSpot private-app token was found sitting in
  plain text in one of them, outside every deny rule. `grep -c`, `grep -l`, `grep -q` and
  `wc -l` still pass, because none of them prints a value. Some repositories are ones
  where you want the agent to read and edit `.env` files: `kit env-access open`, run
  by you, lets `.env*` through in that repository only, and the agent's own attempt to
  run it is refused. `.claude.json` and `.mcp.json` stay covered either way, and a
  sandbox or a `Read()` deny rule in your settings still applies on top.
- **`protect-tests`** refuses three ways a green suite gets faked: adding a skip or focus
  marker to a test file, lowering or removing a coverage threshold in the runner's config,
  and skipping the git hooks (`--no-verify` on any command that runs one, `commit -n`, a `core.hooksPath` emptied or
  unset, `HUSKY=0` or `LEFTHOOK=0` before a git command). It
  also blocks a force push without `--force-with-lease`, a `+ref` included. A deleted test
  is for the reviewer to see, and an edit made through the shell is not seen.
- **`pr-body-gate`** refuses a `gh pr create` or `gh pr edit` whose body is over
  the `kit pr-body` budget, and since 0.15.0 the other doors the same prose used: a
  body PATCHed through `gh api`, a `gh pr comment`, `gh pr review` or `gh issue comment`,
  a comment POSTed through the API, and a Jira comment written through an Atlassian MCP
  tool, all but the first on the comment budget. In a repo with `ledger` false a top-level pull request comment is
  refused outright unless the command carries `KIT_REPLY=1`, which says it answers a
  person. The budgets come from the repo's `prBody`, and the environment still wins. The skill already said to run that check before
  opening the pull request, and on the repository this was built against **17 of
  the 17 pull requests opened in the six days after install were over budget**,
  median 5798 characters of prose against 2000, worst 10545. An instruction that
  is read and agreed with is not a gate. It imports `scripts/pr-body` rather than
  reimplementing the measurement, and follows a variable the same command assigns and a
  file read with `$(cat file)`. It fails open on what it cannot read, a body file not
  written yet or the output of a program, and says that the length was not checked. Raise the
  budget for one repository with `KIT_PR_BODY_MAX`.
- **`gate-env`** refuses a Bash command that runs a gate's tool without the
  environment the gate's `cmd` gives it, and names the `kit gate` that has it. A package
  manager is matched by the script it runs, so a gate on `pnpm test` leaves `pnpm install`
  alone. A
  types gate written as `NODE_OPTIONS=--max-old-space-size=6144 npx tsc` stopped
  running out of memory once it carried that, and the out-of-memory failures that
  followed were all a bare `npx tsc` run beside it.
- **`gate-receipt`** is a `Stop` hook that refuses to end a turn that edited a
  source file in a checkout with a funnel config, on a branch other than its base,
  with no `kit gate` after the edit, by whatever path `kit` was called. A red gate passes: the turn ran it and can
  report what failed. `KIT_GATE_RECEIPT=off` disables it for a session.
- **`compact-verbatim`** is a `PreCompact` hook. Claude Code reads a PreCompact
  hook's stdout as instructions for the summary, and this one asks for every user
  message of 300 or more characters verbatim, listing how each begins. The summary
  already lists the user's messages but shortens the long ones, which carry the
  constraints: on 2026-11-20, over 934 compactions on one machine, 96 of 145 came
  back whole, 10 cut and 39 missing. `kit compact-loss` re-measures that over your
  own transcripts (`--exclude` keeps a folder out). `KIT_COMPACT_VERBATIM=off`
  disables it.
- **`agent-guard`** blocks a generic `Agent`/`Task` dispatch (`general-purpose`, no type,
  `self`) that inherits the session's model instead of naming a smaller one. Across 338
  local dispatches those runs averaged US$ 11.61 each, against US$ 2.30 for `Explore`.
  Scoped agents pass, a `fork` passes, and `KIT_AGENT_GUARD=off` disables it.

- **`wip`** is a `SessionStart` hook. It gives the repository a folder outside `/tmp`, exported
  as `$CLAUDE_WIP`, lists its topics, and deletes a topic 7 days after its last read or write.
  `KIT_WIP_TTL_DAYS` changes the 7 and `KIT_WIP=off` disables it.

Four more ship unregistered: house style, an updater, a rule on when a turn may end, and a
reminder.

- **`no-em-dash`** enforces house style rather than correctness. It exempts
  nothing by default: the earlier version exempted `docs/**` and the root
  markdown files, which contradicted the rule it exists to enforce and left 820
  files carrying the character on the repository it was written against. Export
  `NO_EM_DASH_EXEMPT`, a colon-separated list of regexes, to loosen it. `KIT_NO_EM_DASH=1`
  turns it on inside the plugin's own hook, so use that or the registration below, not both.
- **`context-nudge`** is a `UserPromptSubmit` hook that says, once per band of `kit context`,
  that it is time to compact.
- **`phase-gate`** is a `Stop` hook that refuses to end a turn whose last edit to a
  source file had no command after it. It is the enforcement half of a rule the
  skills already teach: a phase reported done without the command that verifies it
  is the phase that comes back. It does not judge which command ran, because useful
  verification runs from a full suite to a `grep -c` that proves a count, and a hook
  that ranked those would be wrong often enough to get switched off. It ignores
  prose, scratchpad paths, subagent transcripts and turns with no edit. Measured
  against the 66 turns of the session it was written in, it fires on none of them,
  while the first draft fired on the write-then-compile idiom most of those turns
  are made of, which is why a compound Bash call counts as verifying itself.
  `KIT_PHASE_GATE=off` disables it.
- **`plugin-freshness`** is a `SessionStart` hook that updates this plugin, relinks
  the `kit` on PATH, and says in the session's own context when the skills it loaded
  are the previous version. It cannot make a running session current, because
  `claude plugin update` prints "restart required to apply" and means it. What it can
  do is stop the staleness from being silent, and fix the PATH half, which is live
  immediately. It is silent when nothing changed, runs the update at most once every
  six hours, holds a lock so two sessions cannot both write the cache, and exits zero
  on every failure path including offline. Registering it makes `main` your release
  channel, which is only sane because the three `validate` jobs gate `main`.

Register the **shim**, never the Python file. The Python half lives under a directory
named after the version, so registering it directly would pin the hook to one release
and make the hook itself the next thing that goes silently stale. Copying the Python
file has the same fault and is quieter: the copy is right until the next release and
says nothing after it. Measured on the machine this was written on, 2026-08-23:
`~/.claude/hooks/` held an `env-guard` and a `no-em-dash` from three releases back,
so the list of covered files and the list of exemptions actually in force were both
the old ones, while the tests proving the new ones green passed all along.

`kit-hook.sh` is the shim for any hook you register yourself, and takes the hook name
as its argument:

```sh
cp hooks/kit-hook.sh hooks/plugin-freshness.sh ~/.claude/hooks/
```

```jsonc
"PostToolUse": [
  { "matcher": "Write|Edit|NotebookEdit", "hooks": [
      { "type": "command", "timeout": 15,
        "command": "sh ~/.claude/hooks/kit-hook.sh no-em-dash.py" } ] }
],
"SessionStart": [
  { "matcher": "startup|resume", "hooks": [
      { "type": "command", "timeout": 90,
        "command": "sh ~/.claude/hooks/plugin-freshness.sh" } ] }
],
"Stop": [
  { "hooks": [
      { "type": "command", "timeout": 15,
        "command": "sh ~/.claude/hooks/kit-hook.sh phase-gate.py" } ] }
]
```

`plugin-freshness.sh` keeps its own file because it is named in instructions already
followed on other machines. Everything after it goes through `kit-hook.sh`.

Do **not** register `env-guard`, `protect-tests`, `pr-body-gate`, `gate-env` or
`gate-receipt` yourself. The plugin registers all five, and a second registration
runs them twice per tool call and gives the drift above somewhere to hide.

The manual half is one command, and it prints the one line a session cannot run for
itself:

```sh
kit reload      # update, relink kit, then `exec claude -c` in your terminal
```

## Releasing

The version in `.claude-plugin/plugin.json` is the trigger. Bump it, merge to main,
and `release.yml` tags `v<version>` and cuts a release with generated notes once
`validate` has passed on that commit. A push that does not bump the version produces
nothing, which is the point: the tag says what shipped, not how many times main
moved.

`main` is protected: the three `validate` jobs are required and must be up to date,
force pushes and deletions refused, conversations resolved before a merge. Admin
enforcement is off, so the owner can still push directly. Nothing in CI commits to
main, so no bot exception is needed.

## Tests

```sh
for t in tests/test-*.py tests/check-*.py; do python3 "$t" || echo "FAILED $t"; done
python3 tests/grader-selftest.py       # every llm grader has a good and a bad example; --run judges them (paid)
claude plugin validate . --strict      # manifests, skills, agents, commands
npx agnix@0.49.0 .                     # the external spec linter, configured by .agnix.toml
```

CI runs all of those, plus a syntax check per script, `shellcheck`, and a check that no
shipped text contains an em dash. The hook tests pair every "must block" case with a "must
not block" one, because a guard with a false positive gets disabled within a day.

## What has never been run

- The Jira and Azure DevOps adapters are written from the API contract and marked so in
  their own source.
- `kit ratchet` ran on a real branch with ESLint 8; the ESLint 9 flat config path is
  covered by a fake ESLint only.
- The false-positive rate of `kit design` was never measured.

## Upgrading from claude-kit

Until 0.16.0 this plugin was called `claude-kit`, a name Claude Code now reserves
because it reads as one of Anthropic's own. An update cannot cross a rename, so
reinstall once:

```sh
claude plugin uninstall claude-kit@claude-kit
claude plugin marketplace remove claude-kit
claude plugin marketplace add gabrielbsandim/task-funnel
claude plugin install task-funnel@task-funnel
/task-funnel:setup
```

`setup` is the step that moves `kit` off the old copy, which an uninstall leaves on
disk. Hook shims copied into `~/.claude/hooks/` look the plugin up by name, so copy
them again:

```sh
cp ~/.claude/plugins/cache/task-funnel/task-funnel/*/hooks/{kit-hook,plugin-freshness,context-nudge}.sh ~/.claude/hooks/
```

The repository moved to `gabrielbsandim/task-funnel`, and GitHub redirects the old
URL. `kit`, the `CLAUDE_KIT_*` variables and `.claude/funnel.config.json` are unchanged.
