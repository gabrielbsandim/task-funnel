#!/usr/bin/env python3
"""The review plan: one dispatch, the right diff, and a round cap a command enforces.

    python3 tests/test-review-package.py
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RP = os.path.join(KIT, "scripts", "review-package")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("ANTIGRAVITY_")}
CFG = {"base": "main", "risk": {"paths": ["src/money/*", "*/retry-logic.ts"]}, "reviewGuide": "docs/review.md"}
PASS, FAIL = 0, []


def check(name, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        return
    FAIL.append(f"{name}: {detail}")


def git(root, *args):
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"git {' '.join(args)} left {out.returncode}: {out.stdout}{out.stderr}")
    return out.stdout.strip()


def write(root, path, text):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as fh:
        fh.write(text)


def commit(root, message, **files):
    for path, text in files.get("files", {}).items():
        write(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return git(root, "rev-parse", "HEAD")


def plan(root, *args, env=ENV):
    out = subprocess.run([RP, *args], cwd=root, capture_output=True, text=True, env=env)
    return out.returncode, out.stdout, out.stderr


def diff_of(text):
    found = re.search(r"generated files: (\S+) \((\d+) changed lines\)", text)
    return open(found.group(1)).read() if found else ""


def config(root, **extra):
    write(root, ".claude/funnel.config.json", json.dumps({**CFG, **extra}))


def repo():
    root = os.path.realpath(tempfile.mkdtemp(prefix="kit-review-"))
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")
    write(root, ".git/info/exclude", ".claude/\n")
    config(root)
    commit(root, "base", files={"docs/review.md": "look at the fees\n", "src/a.ts": "export const a = 1\n"})
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "switch", "-q", "-c", "feat/x")
    return root


def here_diff(text):
    found = re.search(r"generated files: (\S+)$", text, re.M)
    return open(found.group(1)).read() if found else ""


root = repo()
bare = os.path.realpath(tempfile.mkdtemp(prefix="kit-here-"))
tree = root + "-wt"
try:
    # 1. Nothing to read is a refusal that claims no round.
    code, out, err = plan(root)
    check("1 no commit over the base is refused", code == 3 and "no committed diff" in err, out + err)
    commit(root, "lock", files={"package-lock.json": "{}\n", "src/generated/client.ts": "export {}\n"})
    code, out, err = plan(root)
    check("1 lock and generated files alone are refused", code == 3 and "nothing to review" in err, out + err)
    check("1 the refusal names the files that moved", "package-lock.json, src/generated/client.ts" in err, out + err)
    for bad in ("standard", "--dispatches", "--since", "--base"):
        code, out, err = plan(root, bad)
        check(f"1 {bad} alone is a usage error", code == 1, f"{code} {out}{err}")

    # 2. One dispatch, whose diff holds the change and none of the noise.
    first = commit(root, "change", files={
        "src/a.ts": "export const a = 2 // longer than the base\n", "src/block.json": "{\"kept\": 1}\n", "yarn.lock": "noise\n",
        "vendor/x.ts": "export const vendored = 1\n", "vendor/y.ts": "export const vendored2 = 1\n",
        "pnpm-lock.yaml": "noise\n", "go.sum": "noise\n",
        ".gitattributes": "vendor/x.ts linguist-generated\nvendor/y.ts linguist-generated=true\n"})
    code, out, err = plan(root)
    diff = diff_of(out)
    check("2 the plan runs", code == 0, out + err)
    check("2 it dispatches one reviewer", out.count("dispatch task-funnel:funnel-reviewer") == 1, out)
    check("2 the diff holds the change", "+export const a = 2" in diff, diff[:400])
    check("2 a name that only ends like a lock file stays", "kept" in diff, diff[:400])
    check("2 lock, generated and marked files are out",
          not any(word in diff for word in ("yarn.lock", "package-lock", "pnpm-lock", "go.sum", "generated/client", "vendored =", "vendored2")), diff[:600])
    left = next((line for line in out.splitlines() if "left out of the diff" in line), "")
    check("2 the dispatch names what the diff leaves out", "go.sum" in left and left.endswith("and 2 more") and "src/a.ts" not in left, out)
    check("2 the count is of changed lines, not of headers", "(5 changed lines)" in out, out)
    check("2 the request and the whole spec go with it", "the request as the user wrote it and the whole spec" in out, out)
    check("2 the review guide travels as an absolute path", os.path.join(root, "docs/review.md") in out, out)
    check("2 the direct lane reads on Sonnet and has no verifier",
          "funnel-reviewer with model sonnet, once" in out and "funnel-verifier" not in out
          and "reproduce every finding yourself" in " ".join(out.strip().splitlines()[-2:]), out)

    # 3. The lane: read from risk.paths, before any code exists too, and raised by hand.
    check("3 a plain diff is the direct lane", "lane     direct, round 1 of 1" in out, out)
    check("3 --lane agrees", plan(root, "--lane")[1].startswith("direct"), plan(root, "--lane"))
    named = plan(root, "--lane", "src/a.ts", "src/jobs/retry-logic.ts")[1]
    check("3 a named file is judged before it is written",
          named == "risk     src/jobs/retry-logic.ts matches */retry-logic.ts\n", named)

    # 4. The cap is counted per head and per branch, and only --reset-rounds clears it.
    code, out, err = plan(root)
    check("4 the same head is the same round", code == 0 and "round 1 of 1" in out, out + err)
    second = commit(root, "fix", files={"src/a.ts": "export const a = 3\n"})
    code, out, err = plan(root, "--since", first)
    check("4 the direct lane has no fix round", code == 3 and "one decision per finding" in err, out + err)
    code, out, err = plan(root)
    check("4 a second head on the direct lane is refused", code == 3 and "allows 1" in err and "--reset-rounds" in err,
          out + err)
    code, out, err = plan(root, "risk", "--since", first)
    check("4 the risk lane allows the second", code == 0 and "lane     risk, round 2 of 2" in out, out + err)
    check("4 on the agent's own model, with every finding sent to one verifier, and that is said last",
          "funnel-reviewer, once" in out and "task-funnel:funnel-verifier" in " ".join(out.strip().splitlines()[-2:]), out)
    fix = diff_of(out)
    check("4 a fix round holds the fix alone", "+export const a = 3" in fix and "block.json" not in fix, fix[:400])
    check("4 and says so", f"fix alone, {first[:8]}..{second[:8]}" in out, out)
    commit(root, "money", files={"src/money/fee.ts": "export const fee = 1\n"})
    check("4 --lane with no file reads the branch", plan(root, "--lane")[1].startswith("risk     src/money/fee.ts"),
          plan(root, "--lane"))
    code, out, err = plan(root, "risk", "--since", first)
    check("4 a third head is refused", code == 3 and "allows 2" in err, out + err)
    code, out, err = plan(root, "--reset-rounds")
    check("4 a reset starts over, on the lane the path decides",
          code == 0 and "lane     risk, round 1 of 2   (src/money/fee.ts matches src/money/*)" in out, out + err)

    # 5. A range that is not a fix is refused before it claims a round.
    rounds = os.path.join(root, ".git/claude-kit/review/rounds.feat_x")
    before = open(rounds).read()
    head = commit(root, "more", files={"src/a.ts": "export const a = 4\n"})
    git(root, "switch", "-q", "-c", "elsewhere", "main")
    stray = commit(root, "off the branch", files={"src/b.ts": "export const b = 1\n"})
    git(root, "switch", "-q", "feat/x")
    for since, words in (("deadbeef", "does not resolve"), (stray, "not an ancestor"), (head, "nothing changed")):
        code, out, err = plan(root, "risk", "--since", since)
        check(f"5 --since that {words} is refused", code == 3 and words in err, out + err)
    check("5 none of them claimed a round", open(rounds).read() == before, open(rounds).read())

    # 6. The consult is printed on a first round only, and only when the repository asks.
    check("6 off without the key", "kit consult" not in plan(root, "--reset-rounds")[1])
    config(root, consult={"enabled": True})
    out = plan(root, "--reset-rounds")[1]
    command = re.search(r"kit consult ask --role review --file (\S+) --prompt", out)
    check("6 on with it, over the same diff", bool(command) and "+export const a = 4" in open(command.group(1)).read(), out)
    check("6 off on a fix round", "kit consult" not in plan(root, "risk", "--since", first, "--reset-rounds")[1])
    out = plan(root, "--reset-rounds", env={**ENV, "ANTIGRAVITY_AGENT": "1"})[1]
    check("6 on Antigravity no consult and no plugin prefix",
          "kit consult" not in out and "dispatch funnel-reviewer" in out and "task-funnel:" not in out, out)

    # 7. `slices.all` narrows the diff, on a fix round too, and the retired keys around it
    #    leave the plan alone.
    config(root, slices={"all": "origin/main...HEAD -- src ':(exclude)src/money'", "tests": "x"},
           lenses={"a": {}}, effort={"deep": ["a"]}, reviewModel={"deep": "opus"}, maxRounds=2)
    code, out, err = plan(root, "risk", "--reset-rounds")
    diff = diff_of(out)
    check("7 the repository's own range is honoured",
          code == 0 and "src/a.ts" in diff and "money" not in diff and "gitattributes" not in diff, err + diff[:400])
    check("7 and keeps the noise out", "generated/client" not in diff, diff[:400])
    code, out, err = plan(root, "risk", "--since", second, "--reset-rounds")
    check("7 a fix round moves the range and keeps the paths",
          code == 0 and "+export const a = 4" in diff_of(out) and "money" not in diff_of(out), out + err)

    # 8. From a worktree, an untracked config and its untracked guide still resolve.
    write(root, ".claude/rubric.md", "no if inside if\n")
    config(root, reviewGuide=".claude/rubric.md")
    git(root, "worktree", "add", "-q", "--detach", tree, "HEAD")
    code, out, err = plan(tree, "risk")
    check("8 the guide of the main checkout is printed",
          code == 0 and os.path.join(root, ".claude/rubric.md") in out and f"Worktree: {tree}" in out, out + err)
    code, out, err = plan(os.path.join(root, "src"), "risk", "--reset-rounds")
    check("8 a subdirectory reviews the whole change", code == 0 and "package-lock" not in diff_of(out)
          and "block.json" in diff_of(out), out + err)

    # 9. A path with a space and a repository with no config.
    commit(root, "space", files={"src/money/late fee.ts": "export const late = 1\n"})
    lane = plan(root, "--lane", "src/money/late fee.ts")[1]
    check("9 a path with a space is one path", "src/money/late fee.ts matches" in lane, lane)
    os.unlink(os.path.join(root, ".claude/funnel.config.json"))
    code, out, err = plan(root, "--reset-rounds")
    check("9 the defaults carry a plan", code == 0 and "lane     direct, round 1 of 1" in out, out + err)
    check("9 and say the lane was not read from paths", "no risk.paths" in plan(root, "--lane")[1], plan(root, "--lane"))

    # 10. A fix round runs on the lane of the first, whether a path or a hand decided it.
    config(root)
    for name, args, path in (("path", (), "src/money/a.ts"), ("hand", ("risk",), "src/c.ts")):
        git(root, "switch", "-q", "-c", "fix/" + name, "main")
        first = commit(root, "change", files={path: "export const v = 1\n"})
        check(f"10 {name}: round 1", "lane     risk, round 1 of 2" in plan(root, *args)[1])
        commit(root, "fix", files={"src/ui.ts": f"export const {name} = 1\n"})
        code, out, err = plan(root, "--since", first)
        check(f"10 {name}: the fix round stays on the risk lane", "lane     risk, round 2 of 2" in out, out + err)

    # 11. Paths git would quote or fold into a rename.
    git(root, "switch", "-q", "-c", "fix/paths", "main")
    commit(root, "accent", files={"src/money/ação.ts": "export const x = 1\n"})
    check("11 an accented path still matches", "src/money/ação.ts matches" in plan(root, "--lane")[1], plan(root, "--lane"))
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "mv", "src/money/ação.ts", "src/plain.ts")
    git(root, "commit", "-q", "-m", "move")
    check("11 a file moved out of a risk path counts", plan(root, "--lane")[1].startswith("risk"), plan(root, "--lane"))

    # 13. A slice stacked on another is read without its parent, whose review it already had.
    git(root, "switch", "-q", "-c", "feat/parent", "main")
    parent = commit(root, "parent", files={"src/money/parent.ts": "export const p = 1\n"})
    git(root, "switch", "-q", "-c", "feat/child")
    commit(root, "child", files={"src/child.ts": "export const c = 1\n"})
    code, out, err = plan(root, "--base", parent)
    check("13 --base leaves the parent out", code == 0 and "child.ts" in diff_of(out) and "parent.ts" not in diff_of(out), out + err)
    check("13 and its risk path does not raise the lane", "lane     direct, round 1 of 1" in out, out)
    config(root, slices={"all": "{base}...HEAD -- src"})
    out = plan(root, "--base", "feat/parent", "--reset-rounds")[1]
    check("13 a range of the repository's own keeps its paths", "child.ts" in diff_of(out) and "parent.ts" not in diff_of(out), out)
    config(root)
    code, out, err = plan(root, "--base", "nowhere")
    check("13 a base that does not resolve is refused", code == 3 and "does not resolve" in err, out + err)
    git(root, "branch", "x;touch${IFS}pwned")
    code, out, err = plan(root, "--base", "x;touch${IFS}pwned", "--reset-rounds")
    check("13 a branch name is never run as a command", not glob.glob(os.path.join(root, "pwned*")), out + err)
    git(root, "switch", "-q", "fix/paths")

    # 12. A local base left behind the remote does not bring other people's commits in.
    config(root, slices={"all": "{base}...HEAD -- src"})
    names = plan(root)[1]
    check("12 the range starts at the remote base", "export const a" not in diff_of(names) and "plain.ts" in diff_of(names), names)
    config(root, slices={"all": "HEAD~1"})
    code, out, err = plan(root, "risk", "--since", "HEAD~1", "--reset-rounds")
    check("12 a range --since cannot narrow is refused", code == 3 and "cannot narrow" in err, out + err)
    config(root, risk={"paths": ["*/none/*"]})
    commit(root, "many", files={f"src/many/{'n' * 60}{i}.ts": "x\n" for i in range(1500)})
    code, out, err = plan(root, "--lane")
    check("12 a list longer than a pipe buffer is read", code == 0 and out.startswith("direct"), out + err)

    # 14. --here reads the branch as it stands, in a repository nobody configured.
    git(bare, "init", "-q", "-b", "master")
    git(bare, "config", "user.email", "t@t")
    git(bare, "config", "user.name", "t")
    code, out, err = plan(bare, "--here")
    check("14 a repository with no commit is refused", code == 3 and "no commit yet" in err, out + err)
    commit(bare, "base", files={"a.py": "a = 1\n", ".gitignore": "secret\n"})
    code, out, err = plan(bare, "--here")
    check("14 nothing changed is refused, with the way to read older work", code == 3 and "HEAD~3" in err, out + err)
    git(bare, "switch", "-q", "-c", "work")
    commit(bare, "one", files={"a.py": "a = 2\n", "yarn.lock": "noise\n"})
    write(bare, "a.py", "a = 2\nb = 3\n")
    write(bare, "new file é.py", "c = 4\n")
    write(bare, "secret", "ignored\n")
    before = git(bare, "status", "--porcelain")
    code, out, err = plan(bare, "--here")
    diff = here_diff(out)
    check("14 a local master is the base, with no remote and no config", code == 0 and "+a = 2" in diff, out + err)
    check("14 the uncommitted line is in it, and the lock file is not", "+b = 3" in diff and "yarn.lock" not in diff, diff)
    check("14 a new file is named, an ignored one is not", "    new file é.py\n" in out and "secret" not in out, out)
    check("14 nothing is printed as an error", err == "", err)
    check("14 one reader, on Sonnet", out.count("dispatch task-funnel:funnel-reviewer with model sonnet, once") == 1, out)
    check("14 the repository is left as it was", git(bare, "status", "--porcelain") == before, before)
    check("14 and no round is counted", not glob.glob(os.path.join(bare, ".git/claude-kit/review/rounds.*")), "a ledger")
    write(bare, 'say "hi"\\.py', "d = 5\n")
    write(bare, "poetry.lock", "noise\n")
    out = plan(bare, "--here")[1]
    check("14 a name git would quote is still a new file", '    say "hi"\\.py\n' in out, out)
    check("14 the lock files are named as left out, not as new files",
          "left out of the diff: yarn.lock, poetry.lock\n" in out and "    poetry.lock" not in out, out)
    os.remove(os.path.join(bare, 'say "hi"\\.py'))
    os.remove(os.path.join(bare, "poetry.lock"))
    commit(bare, "two", files={"b.py": "z = 1\n"})
    first, out = out, plan(bare, "--here", "HEAD~1")[1]
    check("14 a diff a reader still has open is not overwritten", here_diff(first) == diff, here_diff(first))
    check("14 a named commit moves the start", "+z = 1" in here_diff(out) and "-a = 1" not in here_diff(out), here_diff(out))
    git(bare, "switch", "-q", "master")
    commit(bare, "theirs", files={"theirs.py": "t = 1\n"})
    git(bare, "switch", "-q", "work")
    check("14 a base that moved on brings nothing of others", "theirs" not in here_diff(plan(bare, "--here", "master")[1]))
    git(bare, "switch", "-q", "-c", "locks")
    commit(bare, "locks", files={"yarn.lock": "more\n"})
    os.rename(os.path.join(bare, "new file é.py"), os.path.join(bare, "secret"))
    git(bare, "checkout", "-q", "--", ".")
    code, out, err = plan(bare, "--here", "HEAD~1")
    check("14 only a lock file changed, and the refusal names it", code == 3 and "(yarn.lock)" in err, out + err)
    git(bare, "switch", "-q", "work")
    git(bare, "branch", "x;touch${IFS}pwned")
    plan(bare, "--here", "x;touch${IFS}pwned")
    check("14 a branch name is never run as a command", not glob.glob(os.path.join(bare, "pwned*")))
    code, out, err = plan(bare, "--here", "nowhere")
    check("14 a commit that does not exist is refused", code == 3 and "does not resolve" in err, out + err)
    write(bare, ".claude/funnel.config.json", json.dumps({"base": "master", "risk": {"paths": ["*fee*"]}, "slices": {"all": "HEAD~1"}, "reviewGuide": "rules.md"}))
    write(bare, "fee.py", "f = 1\n")
    out = plan(bare, "--here")[1]
    check("14 a risk path of a configured repository reads on the agent's own model",
          "funnel-reviewer, once" in out and "fee.py matches *fee*" in out and "+a = 2" in here_diff(out), out)
    check("14 and gets the repository's review rules", f"look for: {bare}/rules.md\n" in out, out)
    out = plan(bare, "--here", env={**ENV, "ANTIGRAVITY_AGENT": "1"})[1]
    check("14 in Antigravity the agent has no prefix", "dispatch funnel-reviewer, once" in out, out)
finally:
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(bare, ignore_errors=True)
    shutil.rmtree(tree, ignore_errors=True)

print(f"{PASS} passed, {len(FAIL)} failed")
for line in FAIL:
    print(f"  FAIL {line}")
sys.exit(1 if FAIL else 0)
