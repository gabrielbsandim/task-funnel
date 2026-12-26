---
description: Review the current branch, uncommitted work included, and prove each bug before reporting it. Needs no setup and changes no file.
argument-hint: "[commit to start from]"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here *) Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here) Read Grep Glob
---

Review the work on this branch and report only the bugs that reproduce. Change no file of the
repository, commit nothing, push nothing: whoever runs this is looking, not delivering.

1. Run this. When the user named a commit, add it as one more argument, in single quotes and exactly as
   written, because a branch name may hold characters the shell acts on: $ARGUMENTS

   ```
   "${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here
   ```

   When it refuses, say why in one sentence, with the command that would work, and stop.

2. Dispatch the reviewer it prints, once, with its lines verbatim, and after them what the branch is
   for: what the user said in this conversation, else the commit messages, named as a guess.

3. Reproduce every finding yourself before reporting it, with a script in a temporary directory or a
   command that writes nothing here. What does not reproduce is dropped and counted. What cannot be run
   here is reported apart, as not proven, with what would prove it.

4. Report in the user's language, most severe first, and nothing before it:
   - one line per proven bug: `file:line`, the input, the wrong result and the right one;
   - what is not proven, if any;
   - the last line: how many findings the reviewer returned, how many reproduced, how many were dropped.

   With none left, say that no bug reproduced, which is not a promise that there is none. Then offer to
   fix them, and stop.
