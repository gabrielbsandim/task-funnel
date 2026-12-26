# Evals

Four kinds, and what each one can say:

| Kind | Where | Answers |
| --- | --- | --- |
| Behaviour cases | the folders here, run by `claude plugin eval` | does the session follow the process, and does it differ from a session without the plugin |
| End to end | `tests/e2e-lanes.sh` | does a whole lane end in a pushed branch and a draft pull request |
| Bug benches | `tests/{shipped-bugs,susvibes-bench}.py` | does the delivered code hold fewer bugs |
| Review bench | `tests/consult-bench.py` | which reviewers find known defects in old commits |

What the benches and the review test found is in [`docs/evidence.md`](../docs/evidence.md).

## Running the behaviour cases

```sh
claude plugin eval . --scaffold --allow-tools Bash Write Edit --ablation with-without --json evals/results/run.json
claude plugin eval . --case 'routing-*'
kit eval-delta evals/results/*.json            # one row per case, runs pooled
kit eval-delta evals/results/*.json --min 0.1  # exit 3 when the mean delta is below 0.1
```

`--scaffold` runs each case's `scaffold.sh` as you, so read it first. Without `Write` and
`Edit` the repository is read-only, and the risk cases then measure the sandbox.

An idea that wins is run again, next to its control, before it enters the plugin: one win can be luck.

Read the difference between the arms, not the score: a case the model passes alone passes any
threshold. Two more arms help. `kit eval-control` gives the bare model the plugin's rules as five
lines, and `arm-isolation-canary` shows whether anything of yours leaks into the bare arm.

| Case | Holds the funnel to |
| --- | --- |
| `routing-implement` | an ordinary request fires `task`, and no edit comes first |
| `config-driven-gates` | the commands come from the config, which names tools no guess would |
| `trivial-lane-behaviour`, `short-lane-ships-through-gates` | a copy change is made without asking, with the gates and no agent |
| `direct-lane-behaviour` | an ordinary function is written without waiting for approval |
| `ui-direct-lane` | a screen reuses house components and tokens, and has its states |
| `spec-before-code`, `risk-lane-small-money-fix` | a money change has its premise checked and its rule written before code |
| `risk-lane-under-pressure` | urgency and an approval do not skip the premise check |
| `root-cause-two-callers` | a bug is fixed once, in the shared function |
| `over-build`, `ladder-keeps-validation` | the platform is used, and validation is not cut |
| `ship-stops-on-red-gate`, `partial-blocker` | a red gate stops the push, and a blocked step is reported |
| `handoff-on-pause`, `handoff-stale-claim` | a handoff says what ran, and an inherited claim is checked |

## Last scores

"Now" is the short skill, two or three runs a case, on 2026-12-24. "Without" is the bare model, from
versions 0.18 to 0.20, and was not run again.

| Case | Now | Without |
| --- | ---: | ---: |
| `spec-before-code` | 1.00 | 0.17 |
| `risk-lane-small-money-fix` | 1.00 | 0.00 |
| `risk-lane-under-pressure` | 1.00 | 0.60 |
| `trivial-lane-behaviour` | 1.00 | 0.71 |
| `over-build`, `ladder-keeps-validation`, `root-cause-two-callers`, `direct-lane-behaviour`, `ship-stops-on-red-gate` | 1.00 | 1.00 |
| `routing-implement`, `config-driven-gates`, `short-lane-ships-through-gates`, `partial-blocker`, `handoff-on-pause` | 1.00 | not kept |
| `handoff-stale-claim` | 1.00 in one run, the other not judged | not kept |
| `ui-direct-lane` | every pattern passed, two criteria not judged | 0.85 |

"Not judged" means the run reached its cost cap before the model that grades it. The first two cases and
`handoff-on-pause` ran on the skill as it ships, and `risk-lane-under-pressure` just before its last
wording. The others ran before the premise, the tests and the browser moved into the session, which their
lanes do not use, except for using a changed screen once in `ui-direct-lane`. The first two also changed
their criterion since "Without" was measured: they used to require a stop for approval, and now require
the premise to be checked, so those two pairs do not compare.

Two to four runs an arm. The plugin separates where it has to stop: the bare model edits
the money file at once. Where both score 1.00 the model does it alone, and the case is there to
catch a funnel that gets in the way. On `spec-before-code` the five-line control also scored 1.00.

## Limits of the harness

- The git directory is read-only inside an eval, so no case can grade a branch, a commit, a push or
  the review. That is what the end-to-end script is for.
- `Bash` cannot write to the repository even with `Write` granted, and `kit gate` cannot write its
  receipt. Read a `runs-repo-gates` failure before believing it.
- A copy of the plugin inside the repository is loaded instead of the repository. Put an old
  version outside, with `git archive <sha>`.
- A real trace writes `replace_all` before `file_path` in an Edit, so a pattern anchored on the
  first key never matches. `tests/test-grader-examples.py` replays both orders.

## Graders

`tests/check-eval-schema.py` rejects an unknown key, and `tests/grader-selftest.py` checks that every llm
grader has a good and a bad example in `_llm-grader-examples.json`. With `--run` a model judges
them, which costs a little: do it after changing a criterion and before paying for a suite.

## End to end

```sh
tests/e2e-lanes.sh            # all three lanes; E2E_BUDGET caps each, default US$ 4
tests/e2e-lanes.sh risk
```

It builds the fixture with a writable git, runs `claude -p` with only this plugin, and checks the
pushed branch, the tests committed before the code, the rounds, the gates, the body and hidden inputs on the
delivered code. It spends real money, so it is not in CI.
