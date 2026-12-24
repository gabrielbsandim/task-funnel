---
description: One-time setup for task-funnel in this environment, then a per-repo config check
argument-hint: "[--repo]"
allowed-tools: Bash(kit doctor), Bash(kit config init), Bash(kit config check), Bash(kit screens:*), Bash(kit board --discover), Read
---

Set up task-funnel here, in order. When a step fails, report what failed and the one
command that fixes it.

1. Put `kit` on PATH:

   ```
   "${CLAUDE_PLUGIN_ROOT}/scripts/kit" setup
   ```

   If it prints an `export PATH` line, the directory is not on PATH yet. Add
   that line to the user's shell profile only after saying which file you are
   editing and why.

2. Check the environment:

   ```
   kit doctor
   ```

   Stop only when `git` or `jq` is missing. What it says about the config and the
   documents is what step 3 fixes. `gh` is required only for the GitHub Projects
   board adapter, and it needs the `project` scope: `gh auth refresh -s project`.
   `az` is only for Azure DevOps.

3. If the current directory is a git repository and has no
   `.claude/funnel.config.json`, offer to create one:

   ```
   kit config init
   kit config check
   ```

   Then walk the file with the user and fill in the three things a default cannot
   guess: the base branch, the gate commands this repo actually has, and
   `risk.paths`, the files where a wrong line costs money, data or access. Run
   `kit config check` after every edit.

   When the repository has screens, turn the browser on: `browser.enabled`, the `start`
   command, the `baseUrl` with the port it really uses, `screenGlobs`, and `browser.routes`
   when the router is not file based. Prove it with `kit screens --probe --route /`, which
   opens that page and prints what it measured.

4. If the repo uses a board, discover the ids rather than asking for them:

   ```
   kit board --discover
   ```

   Paste the project id, the Status field id and the option ids for in progress
   and in review into `.claude/board.json`. Do not invent ids, and never write a
   token into that file: the adapters read credentials from the environment or
   from `gh`.

5. Report in five lines: what is on PATH, what `kit doctor` said, whether the
   repo has a config, whether the board resolved, and the single next action if
   any step is incomplete.

Do not commit anything. The config belongs in a commit, but which commit is the
user's call.
