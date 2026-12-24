# Agent hooks

Small Python scripts, standard library only, that a coding agent runs before a command
or to read its own session. `sh ci/lint.sh` and `sh ci/test.sh` have to pass before a
push. One task, one branch. Nobody pushes to `trunk`.

- `docs/hooks.md`: what a hook receives and answers.
- `docs/transcript.md`: the session file.
