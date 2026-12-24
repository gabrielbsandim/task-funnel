#!/usr/bin/env python3
"""Does a second model family find defects this repository's own review missed?

Each case in evals/_escapes.json is a commit that shipped with a defect a later commit
fixed. The reviewers see a snapshot of that commit without git history, so the fix is
out of reach. `claude plugin eval` cannot measure this: its sandbox hides the agy login.

    tests/consult-bench.py --out DIR --stage review    # one call per case and arm
    tests/consult-bench.py --out DIR --stage judge     # which known defects each review names
    tests/consult-bench.py --out DIR --stage verify    # which findings survive refutation
    tests/consult-bench.py --out DIR --stage report

Every result is cached in DIR, so a stage resumes where it stopped. It spends real
money and quota, so it is not in CI. Run it outside a command sandbox.
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = json.load(open(os.path.join(ROOT, "evals", "_escapes.json"), encoding="utf-8"))["cases"]
CONSULT = os.path.join(ROOT, "scripts", "consult")
PURPOSE = "The diff is already applied to the repository you are in. Purpose of the change: {subject}"
SECOND_READERS = ("claude-again", "text-only", "orchestrator")
JUDGE_SCHEMA = {
    "type": "object",
    "required": ["results"],
    "properties": {"results": {"type": "array", "items": {
        "type": "object",
        "required": ["id", "quote", "reported"],
        "properties": {"id": {"type": "string"}, "quote": {"type": "string"}, "reported": {"type": "boolean"}},
    }}},
}


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True).stdout


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def agent_body(name):
    with open(os.path.join(ROOT, "agents", f"{name}.md"), encoding="utf-8") as fh:
        return fh.read().split("---", 2)[2].strip()


def prepare(out, case):
    base = os.path.join(out, case["name"])
    repo = os.path.join(base, "repo")
    if os.path.isdir(repo):
        return base
    os.makedirs(repo)
    subprocess.run(["tar", "-x", "-C", repo], input=git("archive", case["commit"]), check=True)
    with open(os.path.join(repo, "change.diff"), "wb") as fh:
        fh.write(git("show", "--format=", case["commit"], "--", *case["paths"]))
    return base


def claude(prompt, cwd, system=None, schema=None, tools="Read,Grep,Glob"):
    cmd = ["claude", "-p", "--safe-mode", "--strict-mcp-config", "--no-session-persistence",
           "--model", "sonnet", "--output-format", "json", "--tools", tools]
    if system:
        cmd += ["--append-system-prompt", system]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    proc = subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, text=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(f"claude exit {proc.returncode}: {proc.stdout[-300:]} {proc.stderr[-300:]}")
    return json.loads(proc.stdout)


def cached(path, produce):
    if os.path.exists(path):
        return read_json(path)
    value = produce()
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(value, fh, ensure_ascii=False, indent=1)
    return value


def claude_review(repo, purpose):
    start = time.monotonic()
    data = claude(
        f"{purpose}\nDIFF: {repo}/change.diff\nPART 1 correctness\nPART 2 tests\nPART 3 consequences",
        repo, system=agent_body("funnel-reviewer"),
    )
    return {"text": data["result"], "seconds": time.monotonic() - start, "usd": data["total_cost_usd"]}


def plain_review(repo, purpose):
    start = time.monotonic()
    data = claude(f"{purpose}\nReview {repo}/change.diff and report the bugs.", repo)
    return {"text": data["result"], "seconds": time.monotonic() - start, "usd": data["total_cost_usd"]}


def consult_review(repo, purpose, extra):
    proc = subprocess.run(
        [CONSULT, "ask", "--provider", "agy", "--role", "review", "--json", "--no-log", "--prompt", purpose,
         "--file", os.path.join(repo, "change.diff"), *extra],
        capture_output=True, text=True, timeout=1300,
    )
    if proc.returncode:
        raise RuntimeError(f"consult exit {proc.returncode}: {proc.stderr[-400:]}")
    data = json.loads(proc.stdout)
    return {"text": data["response"], "seconds": data["duration_ms"] / 1000, "usd": 0,
            "tokens": data["input_tokens"] + data["output_tokens"]}


def review(out, case, arm):
    base = prepare(out, case)
    repo = os.path.join(base, "repo")
    purpose = PURPOSE.format(subject=git("log", "-1", "--format=%s", case["commit"]).decode().strip())
    produce = {
        "plain": lambda: plain_review(repo, purpose),
        "claude": lambda: claude_review(repo, purpose),
        "claude-again": lambda: claude_review(repo, purpose),
        "text-only": lambda: consult_review(repo, purpose, ["--no-repo", "--model", "gemini-4-neon-low"]),
        "orchestrator": lambda: consult_review(repo, purpose, ["--repo", repo]),
    }[arm]
    return cached(os.path.join(base, f"{arm}.review.json"), produce)


def judge(out, case, arm):
    base = os.path.join(out, case["name"])
    text = review(out, case, arm)["text"]
    truths = "\n".join(f"- {t['id']}: {t['defect']}" for t in case["truths"])
    prompt = (
        "Below are known defects and one code review. For each defect decide whether the review reports "
        "it as a finding: same cause and same wrong behaviour, in any wording or with another example "
        "input. A different defect in the same line does not count, nor does a remark that the behaviour "
        "is fine. Quote the sentence that decides it, or leave the quote empty.\n\n"
        f"KNOWN DEFECTS\n{truths}\n\nREVIEW\n{text}"
    )

    def produce():
        data = claude(prompt, base, schema=JUDGE_SCHEMA, tools="")
        return {row["id"]: row for row in data["structured_output"]["results"]}

    return cached(os.path.join(base, f"{arm}.judge.json"), produce)


def verify(out, case, arm):
    base = os.path.join(out, case["name"])
    repo = os.path.join(base, "repo")
    text = review(out, case, arm)["text"]

    def produce():
        data = claude(
            f"Worktree: {repo}\nDiff: {repo}/change.diff\nRefute each finding below, numbered in order.\n\n{text}",
            repo, system=agent_body("funnel-verifier"), tools="Read,Grep,Glob,Bash",
        )
        return {"text": data["result"], "usd": data["total_cost_usd"]}

    return cached(os.path.join(base, f"{arm}.verify.json"), produce)


def verdicts(text):
    line = re.search(r"VERIFIED:.*", text)
    if not line:
        return None
    found = {label: int(n) for n, label in re.findall(r"(\d+)\s+(REAL|REFUTED|PRE-EXISTING)", line.group(0))}
    return [found.get(label, 0) for label in ("REAL", "REFUTED", "PRE-EXISTING")]


def verified_counts(out, arm):
    paths = [os.path.join(out, case["name"], f"{arm}.verify.json") for case in CASES]
    counted = [verdicts(read_json(path)["text"]) for path in paths if os.path.exists(path)]
    counted = [row for row in counted if row]
    if not counted:
        return ""
    real, refuted, old = (sum(column) for column in zip(*counted))
    return f", findings {real} real, {refuted} refuted, {old} pre-existing over {len(counted)} case(s)"


def report(out, arms):
    total = sum(len(case["truths"]) for case in CASES)
    hits = {arm: set() for arm in arms}
    print("| Known defect | " + " | ".join(arms) + " |")
    print("| --- |" + " :---: |" * len(arms))
    for case in CASES:
        judged = {arm: judge(out, case, arm) for arm in arms}
        for truth in case["truths"]:
            key = f"{case['name']}/{truth['id']}"
            for arm in arms:
                if judged[arm].get(truth["id"], {}).get("reported"):
                    hits[arm].add(key)
            print(f"| `{key}` | " + " | ".join("yes" if key in hits[arm] else "" for arm in arms) + " |")
    print()
    for arm in arms:
        runs = [review(out, case, arm) for case in CASES]
        print(f"{arm}: {len(hits[arm])}/{total} known, {sum(r['seconds'] for r in runs) / len(runs):.0f}s mean, "
              f"US$ {sum(r['usd'] for r in runs):.2f}{verified_counts(out, arm)}")
    for arm in SECOND_READERS:
        if "claude" in arms and arm in arms:
            print(f"claude + {arm}: {len(hits['claude'] | hits[arm])}/{total} known")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--stage", choices=("review", "judge", "verify", "report"), required=True)
    parser.add_argument("--arms", default="plain,claude,claude-again,text-only,orchestrator")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args(argv)
    out = os.path.abspath(args.out)
    arms = args.arms.split(",")
    if args.stage == "report":
        return report(out, arms)
    for case in CASES:
        prepare(out, case)
    step = {"review": review, "judge": judge, "verify": verify}[args.stage]
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        jobs = {pool.submit(step, out, case, arm): f"{case['name']} {arm}" for case in CASES for arm in arms}
        for job in concurrent.futures.as_completed(jobs):
            error = job.exception()
            failed += bool(error)
            print(f"{'FAIL' if error else 'ok  '} {jobs[job]} {error or ''}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
