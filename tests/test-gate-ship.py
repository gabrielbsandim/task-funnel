#!/usr/bin/env python3
"""`kit gate ship` answers for the commits a push sends, not for the files on disk."""
import json
import os
import subprocess
import sys
import tempfile

GATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gate")
failures = 0


def check(name, ok, got=""):
    global failures
    print("%s %s%s" % ("ok   " if ok else "FAIL ", name, "" if ok else "  got: %s" % (got,)))
    failures += not ok


def git(root, *args):
    subprocess.run(["git", "-C", root, "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


def write(root, name, text):
    with open(os.path.join(root, name), "w") as fh:
        fh.write(text)


def gate(root, *args):
    done = subprocess.run(["bash", GATE, *args], cwd=root, capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


with tempfile.TemporaryDirectory() as root:
    git(root, "init", "-q", "-b", "main")
    os.makedirs(os.path.join(root, ".claude"))
    write(root, ".claude/funnel.config.json", json.dumps({
        "base": "main", "gates": {"test": {"cmd": "echo ran >> .git/ran"}},
        "stages": {"implement_first_pass": ["test"], "ship": ["test"]}}))
    write(root, "a.ts", "1\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")

    write(root, "a.ts", "2\n")
    code, out = gate(root, "ship")
    check("an uncommitted fix stops the ship gate", code == 1 and "a.ts" in out, (code, out))
    check("and no gate ran on it", not os.path.exists(os.path.join(root, ".git", "ran")))
    git(root, "add", "a.ts")
    code, out = gate(root, "ship")
    check("a staged change is not a commit either", code == 1 and "a.ts" in out, (code, out))
    code, out = gate(root, "implement_first_pass")
    check("the other stages still run before the commit", code == 0, (code, out))
    code, out = gate(root, "--verify", "ship")
    check("--verify reads receipts and leaves a hook's push alone", code == 0, (code, out))

    code, out = gate(root, "implement_fix_round")
    check("a config with no fix stage runs the first pass", code == 0 and "test" in out, (code, out))
    code, out = gate(root, "nope")
    check("any other unknown stage still fails", code == 1 and "lists no gates" in out, (code, out))

    git(root, "commit", "-q", "-m", "fix")
    write(root, "notes.txt", "draft\n")
    write(root, ".bashrc", "")
    code, out = gate(root, "ship")
    check("a committed tree ships", code == 0, (code, out))
    check("a forgotten new file is named", "notes.txt is in no commit" in out, out)
    check("an empty placeholder is not", ".bashrc" not in out, out)

    write(root, "configuração.ts", "1\n")
    code, out = gate(root, "ship")
    check("an accented name is named too", "configuração.ts is in no commit" in out, out)
    for n in range(30):
        write(root, "out%d.log" % n, "x\n")
    code, out = gate(root, "ship")
    check("a pile of loose files is capped", code == 0 and out.count("is in no commit") == 10, out)

    write(root, ".claude/funnel.config.json", json.dumps({
        "base": "main", "gates": {"fmt": {"cmd": "echo formatted > a.ts"}}, "stages": {"ship": ["fmt"]}}))
    git(root, "commit", "-q", "-am", "config")
    code, out = gate(root, "ship")
    check("a gate that rewrites a file does not pass", code == 1 and "rewrote" in out and "a.ts" in out, (code, out))
    git(root, "commit", "-q", "-am", "formatted")
    code, out = gate(root, "ship")
    check("and passes once that is committed", code == 0, (code, out))

sys.exit(failures > 0)
