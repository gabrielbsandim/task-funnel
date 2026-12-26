---
description: Review the current branch, uncommitted work included, prove each bug before reporting it, and name the parts of the change no test notices. Needs no setup and changes no file.
argument-hint: "[commit to start from]"
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here *) Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here) Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" unnoticed --here *) Bash("${CLAUDE_PLUGIN_ROOT}/scripts/kit" unnoticed --here) Read Grep Glob
---

Review the work on this branch and report only the bugs that reproduce. Change no file of the
repository, commit nothing, push nothing: whoever runs this is looking, not delivering.

1. Run this. When the user named a commit, add it as one more argument, in single quotes and exactly as
   written, because a branch name may hold characters the shell acts on: $ARGUMENTS

   ```
   "${CLAUDE_PLUGIN_ROOT}/scripts/kit" review --here
   ```

   When it refuses, say why in one sentence, with the command that would work, and stop.

2. Start this in the background, with the same commit when there is one, and go on without waiting. It
   undoes the change one piece at a time in a copy, runs the tests, and names the pieces no test notices.
   When it exits 3 it could not judge: its reason is one line at the end of the report.

   ```
   "${CLAUDE_PLUGIN_ROOT}/scripts/kit" unnoticed --here
   ```

3. Dispatch the reviewer the first command prints, once, with its lines verbatim, and after them what the branch is
   for: what the user said in this conversation, else the commit messages, named as a guess.

4. Reproduce every finding yourself before reporting it, with a script in a temporary directory or a
   command that writes nothing here. What does not reproduce is dropped and counted. What cannot be run
   here is reported apart, as not proven, with what would prove it.

5. Report in the user's language, most severe first, and nothing before it. Do not hold the bugs back for
   the background run: when it is still going, say its list comes next, and give it when it ends.
   - one line per proven bug: `file:line`, the input, the wrong result and the right one;
   - what is not proven, if any;
   - the last line: how many findings the reviewer returned, how many reproduced, how many were dropped.

   With none left, say that no bug reproduced, which is not a promise that there is none.

6. Read the code around each piece the background run lists, and give it one of three answers. It is a
   question about the tests, never a proven bug, and a piece the reviewer also found is one entry, not two:
   - **a test is missing**: `file:line`, what would break without the piece and for whom, in one line;
   - **the code is not needed**: `file:line`, and what already does its work. Never remove it yourself;
   - **fine as it is**: only counted, with the reason in a few words.

   When the tool names a slow test it did not run, read that test before answering: a piece it covers is
   fine as it is. When it says the tests stay green with the whole file broken, no test that ran reads that
   file: give one answer for the file, not one per piece. The type check settles only plain wiring, a
   required value handed on by name. It keeps other code from vanishing, not from being wrong: ask what a
   wrong version that still compiles would do.

   Removed code comes in a list apart. Search for who still used it, and mention only what somebody did.

   Keep the tool's own lines about what it did not ask, because silence there reads as "all tested".

7. Offer to fix the bugs and to write the missing tests, and stop. A test written for a piece has to fail
   with that piece undone and pass with it in place, both seen, or it proves nothing.
