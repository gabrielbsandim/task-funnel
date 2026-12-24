#!/usr/bin/env python3
"""The config: how it merges over the defaults, and each verdict of `kit config check`.

    python3 tests/test-funnel-config.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(KIT, "scripts", "funnel-config")
GOOD = {"base": "main", "gates": {"lint": {"cmd": "true"}, "test": {"cmd": "echo t"}}, "stages": {"ship": ["lint", "test"]}}
BROWSER = {"enabled": True, "baseUrl": "http://localhost:1", "start": "x", "appDir": "src", "artifactsDir": "shots"}
passes, failures = 0, []


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        return
    failures.append(f"{name}: {detail}")


def git(root, *args):
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args], cwd=root, check=True, capture_output=True)


def repo(config=None, base="main", files=()):
    root = tempfile.mkdtemp(prefix="kit-config-", dir=top)
    git(root, "init", "-q", "-b", base)
    git(root, "commit", "-q", "--allow-empty", "-m", "base")
    git(root, "update-ref", f"refs/remotes/origin/{base}", "HEAD")
    os.makedirs(root + "/src")
    os.makedirs(root + "/.claude")
    with open(root + "/.gitignore", "w") as fh:
        fh.write("shots/\n")
    for path, text in dict(files).items():
        with open(os.path.join(root, path), "w") as fh:
            fh.write(text)
    if config is not None:
        with open(root + "/.claude/funnel.config.json", "w") as fh:
            json.dump(config, fh)
    return root


def run(root, *args):
    out = subprocess.run([CFG, *args], cwd=root, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr


# (name, what is added to a good config, the exit code, a line it must print)
VERDICTS = [
    ("a good config", {}, 0, "\nok"),
    ("an unknown key", {"gate": {}}, 1, "unknown key(s): gate"),
    ("a retired key", {"lenses": {}}, 0, "retired  lenses"),
    ("retired lenses", {"lenses": {}}, 0, "move the documents it names into reviewGuide"),
    ("a retired part", {"lanes": {"risk": {"effort": "deep"}}}, 0, "retired  lanes.risk.effort"),
    ("a base with no remote", {"base": "trunk"}, 1, "base     origin/trunk does not exist"),
    ("a document that is missing", {"docs": {"pipeline": "docs/no.md"}}, 1, "docs/no.md missing"),
    ("AGENTS.md asked for and missing", {"docs": {"entry": "AGENTS.md"}}, 1, "AGENTS.md missing"),
    ("a guide that is missing", {"reviewGuide": "no.md"}, 1, "guide    no.md missing"),
    ("a stage with an unknown gate", {"stages": {"ship": ["nope"]}}, 1, 'names gate "nope"'),
    ("a slice path that is missing", {"slices": {"all": "main...HEAD -- nowhere"}}, 1, 'names "nowhere"'),
    ("a gate that covers itself", {"gates": {"lint": {"cmd": "true", "covers": ["lint"]}, "test": {"cmd": "echo t"}}}, 1, "covers itself"),
    ("a gate that covers nothing real", {"gates": {"lint": {"cmd": "true", "covers": ["x"]}, "test": {"cmd": "echo t"}}}, 1, 'covers "x"'),
    ("gateJobs as a word", {"gateJobs": "two"}, 1, "positive integer"),
    ("gateJobs at zero", {"gateJobs": 0}, 1, "at least 1"),
    ("the same command twice", {"gates": {"lint": {"cmd": "a b"}, "test": {"cmd": "a b"}}}, 1, "are the same command"),
    ("a command plus a flag", {"gates": {"lint": {"cmd": "a b"}, "test": {"cmd": "a b --cov"}}}, 1, "pays for that work twice"),
    ("a browser that is off", {"browser": {"enabled": False, "artifactsDir": "elsewhere"}}, 0, "disabled"),
    ("a browser that is on", {"browser": BROWSER}, 0, "browser  enabled"),
    ("artifacts git would see", {"browser": {**BROWSER, "artifactsDir": "elsewhere"}}, 1, "not in .gitignore"),
    ("a browser with no url", {"browser": {**BROWSER, "baseUrl": ""}}, 1, "names no url"),
    ("an app folder that is missing", {"browser": {**BROWSER, "appDir": "nowhere"}}, 1, "does not exist, so no route"),
    ("a viewport with no height", {"browser": {**BROWSER, "viewports": [{"name": "m", "width": 1}]}}, 1, 'viewport "m"'),
    ("a browser with no login", {"browser": {**BROWSER, "auth": {"loginPath": "/login", "userEnv": "", "passEnv": ""}}}, 0, "browser  enabled"),
    ("a password in the config", {"browser": {**BROWSER, "auth": {"passEnv": "hunter-2!"}}}, 1, "must be the NAME"),
    ("a route that is not a path", {"browser": {**BROWSER, "routes": {"a": "home"}}}, 1, "not a path starting with /"),
]

top = tempfile.mkdtemp(prefix="kit-configs-")
try:
    def verdict(case):
        name, extra, want, line = case
        return name, want, line, run(repo({**GOOD, **extra}), "check")

    with ThreadPoolExecutor(4) as pool:
        for name, want, line, (code, out) in pool.map(verdict, VERDICTS):
            check(f"check: {name}", code == want and line in out, f"exit {code}\n{out}")

    root = repo(None, base="trunk", files={"pnpm-lock.yaml": ""})
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    printed = json.loads(run(root, "print")[1])
    check("no config: the base is detected", printed["base"] == "trunk", printed["base"])
    check("no config: the package manager is detected", printed["gates"]["lint"]["cmd"].startswith("pnpm "), printed["gates"])
    check("no config: there is a stage per moment",
          {"implement_first_pass", "implement_fix_round", "ship"} <= set(printed["stages"]), printed["stages"])
    check("init writes a config", run(root, "init")[0] == 0 and os.path.isfile(root + "/.claude/funnel.config.json"))
    check("with the stages the skill names", "implement_fix_round" in run(root, "get", ".stages")[1])
    check("and never writes over one", run(root, "init")[0] == 1)

    root = repo({**GOOD, "ledger": False, "worktree": {"path": "../{repo}-{issue}"}, "maxRounds": 3})
    printed = json.loads(run(root, "print")[1])
    check("merge: gates are the repository's alone", set(printed["gates"]) == {"lint", "test"}, printed["gates"])
    check("merge: stages too", set(printed["stages"]) == {"ship"}, printed["stages"])
    check("merge: the rest keeps its defaults", printed["worktree"]["skipSetupWhenDocOnly"] is True, printed["worktree"])
    check("merge: the direct lane keeps its one round", run(root, "get", ".lanes.direct.maxRounds")[1].strip() == "1")
    check("get prints a false", run(root, "get", ".ledger")[1].strip() == "false", run(root, "get", ".ledger"))
    check("get prints nothing for a missing key", run(root, "get", ".nope")[1] == "", run(root, "get", ".nope"))
    check("{repo} is filled in", os.path.basename(root) in printed["worktree"]["path"], printed["worktree"])
finally:
    shutil.rmtree(top, ignore_errors=True)

print(f"{passes} passed, {len(failures)} failed")
for line in failures:
    print(f"  FAIL {line}")
sys.exit(1 if failures else 0)
