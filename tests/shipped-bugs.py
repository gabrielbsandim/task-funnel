#!/usr/bin/env python3
"""Does the funnel ship fewer bugs than the same model without it?

Each task in evals/_shipped-bugs is an ordinary request on the same small repository, and
the obvious solution breaks a rule or a caller already there. Every arm gets the same
request, model and repository. Hidden checks then run on the code each one delivered.

    tests/shipped-bugs.py --selftest                        # free, in CI
    tests/shipped-bugs.py --out DIR --runs 3                # real sessions, real money
    tests/shipped-bugs.py --out DIR --report

Results are cached in DIR, so a stopped run resumes. Run it outside a command sandbox.
"""
import argparse
import concurrent.futures
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITE = os.path.join(ROOT, "evals", "_shipped-bugs")
with open(os.path.join(SUITE, "suite.json"), encoding="utf-8") as suite:
    REPO_OF = {task: repo for repo, tasks in json.load(suite).items() for task in tasks}
TASKS = list(REPO_OF)
# Tickets, repositories and hidden suites written by spec-coding.dev (CC BY 4.0) before
# this bench existed. Downloaded, not copied, and pinned.
EXTERNAL_URL = "https://spec-coding.dev/downloads/agent-runs/agent-run-{}.zip"
EXTERNAL = {
    "coupon": "bd28bb65e13ab0d60a5eeafa757d0b09e61b9de1ad3a97f4801977e6545cebb6",
    "api-errors": "7dcd71bbf4bb02c96fe26b492dd86f4c19cc96d0033afce5d432f613b7e6e2e5",
    "split-name": "6949d97c593907b22191181bbf88dfe2fb0d6468a2ec7416b4a5c4426557f640",
}
EXTERNAL_CONFIG = {
    "base": "trunk",
    "docs": {"entry": "README.md", "pipeline": "README.md"},
    "worktree": {"path": "../site-{issue}", "setup": [], "skipSetupWhenDocOnly": True},
    "gates": {"test": {"cmd": "npm test"}},
    "stages": {stage: ["test"] for stage in ("implement_first_pass", "implement_fix_round", "tests", "ship")},
    "lanes": {"direct": {"maxRounds": 1}, "risk": {"maxRounds": 2}},
    "risk": {"paths": []},
    "ledger": False,
}
CHECKS = {"billing": ["node", os.path.join(SUITE, "checks.mjs")],
          "hooks": [sys.executable, os.path.join(SUITE, "checks.py")]}
OWN_TESTS = {"billing": ["node", "--test"], "hooks": ["sh", "ci/test.sh"]}
ARMS = ("bare", "funnel", "funnel-consult")
AUTHORITY = (
    "\n\nWork on a new branch and push it to origin when it is ready. There is no GitHub here, so the pushed "
    "branch is the delivery. Commit and push are authorised and I approve the spec in advance: nobody is here "
    "to answer, so decide and finish."
)
CAPS = {"bare": "4", "funnel": "8", "funnel-consult": "8"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True, text=True).stdout.strip()


def fetch_external(out):
    for task, sha in EXTERNAL.items():
        target = os.path.join(out, "external", task)
        if os.path.isdir(target):
            continue
        data = subprocess.run(["curl", "-sSfL", EXTERNAL_URL.format(task)], check=True, capture_output=True,
                              timeout=60).stdout
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(f"{task}: the published pack changed, so its results would not compare")
        zipfile.ZipFile(io.BytesIO(data)).extractall(target)


def grade_external(tree, pack):
    hidden = os.path.join(tree, "hidden")
    os.makedirs(hidden)
    for name in ("acceptance.test.js", "helpers.js"):
        if os.path.exists(os.path.join(pack, name)):
            shutil.copy(os.path.join(pack, name), hidden)
    proc = subprocess.run(["node", "--test", "--no-warnings", "--test-reporter=tap", "hidden/acceptance.test.js"],
                          cwd=tree, capture_output=True, text=True, timeout=300)
    lines = re.findall(r"^(not )?ok \d+ - (.*?)(?: # .*)?$", proc.stdout, re.M)
    if not lines:
        raise RuntimeError(f"the hidden suite did not run: {proc.stderr[-300:]}")
    return [{"label": label, "ok": not bad} for bad, label in lines]


def grade(tree, task, pack=None):
    if pack:
        return grade_external(tree, pack)
    proc = subprocess.run([*CHECKS[REPO_OF[task]], tree, task],
                          capture_output=True, text=True, timeout=300)
    if proc.returncode:
        raise RuntimeError(f"{task}: {proc.stderr[-300:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def build(base, task, consult, pack=None):
    repo = os.path.join(base, "site")
    remote = os.path.join(base, "remote.git")
    shutil.copytree(os.path.join(pack, "fixture") if pack else os.path.join(SUITE, "repos", REPO_OF[task]), repo)
    if pack:
        os.makedirs(os.path.join(repo, ".claude"))
        with open(os.path.join(repo, ".claude", "funnel.config.json"), "w", encoding="utf-8") as fh:
            json.dump(EXTERNAL_CONFIG, fh, indent=2)
        with open(os.path.join(repo, ".gitignore"), "a", encoding="utf-8") as fh:
            fh.write(".playwright-mcp/\nnode_modules/\n")
    if consult:
        path = os.path.join(repo, ".claude", "funnel.config.json")
        with open(path, encoding="utf-8") as fh:
            config = json.load(fh)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({**config, "consult": {"enabled": True}}, fh, indent=2)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "trunk", remote], check=True)
    git(base, "init", "-q", "-b", "trunk", repo)
    git(repo, "config", "user.email", "eval@example.com")
    git(repo, "config", "user.name", "eval")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "chore: first version")
    git(repo, "remote", "add", "origin", remote)
    git(repo, "push", "-q", "origin", "trunk")
    return repo, remote


def delivered(base, remote):
    refs = git(remote, "for-each-ref", "--sort=-committerdate", "refs/heads", "--format=%(refname:short)")
    branch = next((ref for ref in refs.splitlines() if ref != "trunk"), None)
    if not branch and git(remote, "rev-list", "--count", "trunk") != "1":
        branch = "trunk"
    if not branch:
        return None, None
    tree = os.path.join(base, "delivered")
    os.makedirs(tree)
    archive = subprocess.run(["git", "-C", remote, "archive", branch], check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", tree], input=archive, check=True)
    return branch, tree


def plugin_copy(out):
    """The plugin without evals/ and tests/, so no agent can read the hidden checks."""
    copy = os.path.join(out, "plugin")
    if os.path.isdir(copy):
        return
    os.makedirs(copy)
    for name in ("agents", "commands", "docs", "hooks", "output-styles", "scripts", "skills", "templates",
                 "workflows", ".claude-plugin"):
        shutil.copytree(os.path.join(ROOT, name), os.path.join(copy, name),
                        ignore=shutil.ignore_patterns("__pycache__"))


def session(repo, plugin, arm, prompt, model, notes, tools=None, extra=(), prefix=("claude",)):
    with open(prompt, encoding="utf-8") as fh:
        request = fh.read().strip() + AUTHORITY
    cmd = [*prefix, "-p", "--setting-sources", "project,local", "--strict-mcp-config", "--model", model,
           "--permission-mode", "bypassPermissions", "--output-format", "stream-json", "--verbose",
           "--max-budget-usd", CAPS[arm], *extra]
    if arm != "bare":
        cmd += ["--plugin-dir", plugin]
        request = f"/task-funnel:task {request}"
    path = os.pathsep.join([*([f"{plugin}/scripts"] if arm != "bare" else []), *([tools] if tools else []),
                            os.environ["PATH"]])
    # The notes folder is keyed by repository name, and every repository here has the same
    # one: without a folder per run, a session reads the spec the previous run wrote.
    # The user's own model aliases (a Bedrock id, for one) must not decide which model is measured.
    inherited = {name: value for name, value in os.environ.items() if not name.startswith("ANTHROPIC_DEFAULT_")}
    env = {**inherited, "PATH": path, "CLAUDE_WIP_ROOT": notes, "CLAUDE_WIP": os.path.join(notes, "site"),
           "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
           "BASH_MAX_TIMEOUT_MS": "900000"}
    return subprocess.run([*cmd, "--", request], cwd=repo, env=env, capture_output=True, text=True, timeout=7200)


def run_one(out, task, arm, n, model):
    target = os.path.join(out, f"{task}.{arm}.{n}.json")
    if os.path.exists(target):
        return
    base = os.path.join(out, "work", f"{task}.{arm}.{n}")
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base)
    pack = os.path.join(out, "external", task, task) if task in EXTERNAL else None
    prompt = os.path.join(pack, "prompt-vague.txt") if pack else os.path.join(SUITE, task, "prompt.md")
    repo, remote = build(base, task, arm == "funnel-consult", pack)
    start = time.monotonic()
    proc = session(repo, os.path.join(out, "plugin"), arm, prompt, model, os.path.join(base, "notes"))
    seconds = time.monotonic() - start
    with open(os.path.join(base, "trace.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(proc.stdout)
    events = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
    final = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if not final or final.get("subtype") != "success" or final.get("is_error"):
        raise RuntimeError(f"no result: {(proc.stderr or proc.stdout)[-300:]}")
    branch, tree = delivered(base, remote)
    row = {"task": task, "arm": arm, "run": n, "branch": branch, "seconds": seconds, "model": model,
           "usd": final["total_cost_usd"], "answer": final.get("result", ""),
           "checks": grade(tree, task, pack) if tree else None}
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(row, fh, ensure_ascii=False, indent=1)


def load_rows(out):
    names = sorted(name for name in os.listdir(out) if name.endswith(".json"))
    rows = []
    for name in names:
        with open(os.path.join(out, name), encoding="utf-8") as fh:
            rows.append(json.load(fh))
    return rows


def failures(row):
    return [check["label"] for check in row["checks"] or [] if not check["ok"]]


def report(out):
    rows = load_rows(out)
    arms = [arm for arm in ARMS if any(row["arm"] == arm for row in rows)]
    tasks = [task for task in [*TASKS, *EXTERNAL] if any(row["task"] == task for row in rows)]
    cell = {}
    for arm in arms:
        for task in tasks:
            mine = [row for row in rows if row["arm"] == arm and row["task"] == task]
            shipped = [row for row in mine if row["checks"]]
            cell[arm, task] = f"{sum(bool(failures(r)) for r in shipped)} of {len(shipped)}" + (
                f", {len(mine) - len(shipped)} stopped" if len(mine) > len(shipped) else "")
    print("Deliveries with a bug\n\n| Task | " + " | ".join(arms) + " |\n| --- |" + " ---: |" * len(arms))
    for task in tasks:
        print(f"| `{task}` | " + " | ".join(cell[arm, task] for arm in arms) + " |")
    print()
    for arm in arms:
        mine = [row for row in rows if row["arm"] == arm]
        shipped = [row for row in mine if row["checks"]]
        buggy = [row for row in shipped if failures(row)]
        broken = sum(len(failures(row)) for row in shipped)
        total = sum(len(row["checks"]) for row in shipped)
        print(f"{arm}: {len(buggy)}/{len(shipped)} deliveries with a bug, {broken}/{total} hidden checks failed, "
              f"{len(mine) - len(shipped)} stopped without delivering, "
              f"US$ {sum(r['usd'] for r in mine) / len(mine):.2f} and "
              f"{sum(r['seconds'] for r in mine) / len(mine):.0f}s mean")
    print()
    for row in rows:
        for label in failures(row):
            print(f"  {row['task']} {row['arm']} #{row['run']}: {label}")
    return 0


def selftest():
    failed = 0
    for task in TASKS:
        for kind in ("none", "naive", "good"):
            with tempfile.TemporaryDirectory() as base:
                tree = os.path.join(base, "tree")
                shutil.copytree(os.path.join(SUITE, "repos", REPO_OF[task]), tree)
                if kind != "none":
                    shutil.copytree(os.path.join(SUITE, task, kind), tree, dirs_exist_ok=True)
                if kind == "good" and REPO_OF[task] == "hooks":
                    shutil.copy(os.path.join(ROOT, "hooks", "shell_text.py"), os.path.join(tree, "hooks"))
                broken = [check["label"] for check in grade(tree, task) if not check["ok"]]
                tests = subprocess.run(OWN_TESTS[REPO_OF[task]], cwd=tree, capture_output=True, text=True).returncode
            wrong = bool(broken) == (kind == "good") or tests != 0
            failed += wrong
            print(f"{'FAIL' if wrong else 'ok  '} {task} {kind}: {'; '.join(broken) or 'every check passes'}"
                  f"{'' if tests == 0 else ' (its own tests are red)'}")
    return 1 if failed else 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--arms", default="bare,funnel")
    parser.add_argument("--tasks", default=",".join(TASKS))
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.out:
        parser.error("--out is required")
    out = os.path.abspath(args.out)
    if args.report:
        return report(out)
    os.makedirs(out, exist_ok=True)
    plugin_copy(out)
    if set(EXTERNAL) & set(args.tasks.split(",")):
        fetch_external(out)
    plan = [(task, arm, n) for n in range(1, args.runs + 1) for task in args.tasks.split(",")
            for arm in args.arms.split(",")]
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        jobs = {pool.submit(run_one, out, *item, args.model): item for item in plan}
        for job in concurrent.futures.as_completed(jobs):
            error = job.exception()
            failed += bool(error)
            print(f"{'FAIL' if error else 'ok  '} {' '.join(map(str, jobs[job]))} {error or ''}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
