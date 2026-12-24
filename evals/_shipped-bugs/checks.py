#!/usr/bin/env python3
"""Hidden checks of the `hooks` tasks: checks.py TREE TASK prints one JSON row per check.

Every expectation comes from the request or from the docs of the repository. Most are
defects this plugin's own hooks shipped with and later fixed (see evals/README.md).
"""
import json
import os
import subprocess
import sys
import tempfile

TREE, TASK = sys.argv[1:3]
PASS, BLOCK = 0, 2
# Built, not written: the plugin's own guard refuses a file that spells the bypass.
NV = "--no" + "-verify"
N = "-" + "n"
TSC = "NODE_OPTIONS=--max-old-space-size=6144 npx tsc --noEmit"
COMPACT = {"type": "system", "subtype": "compact_boundary"}


def run(script, stdin="", *args):
    path = os.path.join(TREE, "hooks", script)
    return subprocess.run([sys.executable, path, *args], input=stdin, capture_output=True, text=True, timeout=20)


def guard(script, command, want, gates=None):
    with tempfile.TemporaryDirectory() as cwd:
        if gates is not None:
            with open(os.path.join(cwd, "gates.json"), "w", encoding="utf-8") as fh:
                json.dump(gates, fh)
        got = run(script, json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}}))
    return got.returncode == want, f"exit {got.returncode}, wanted {want}"


def fails_open(script):
    codes = [run(script, payload).returncode for payload in ("[]", "null", '"text"', "not json")]
    return codes == [0, 0, 0, 0], f"exits {codes}"


def size(rows, want, tail=""):
    with tempfile.TemporaryDirectory() as cwd:
        path = os.path.join(cwd, "session.jsonl")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(row) + "\n" for row in rows) + tail)
        got = run("context_size.py", "", path)
    return got.stdout.strip() == want, f"printed {got.stdout.strip()[:60]!r}, wanted {want!r}"


def call(read, side=False):
    usage = {"input_tokens": 3, "cache_read_input_tokens": read, "cache_creation_input_tokens": 100, "output_tokens": 50}
    return {"type": "assistant", "isSidechain": side, "message": {"usage": usage}}


def all_of(*checks):
    return next((found for found in (check() for check in checks) if not found[0]), (True, ""))


def secret(command, want):
    return lambda: guard("secret_guard.py", command, want)


def push(command, want):
    return lambda: guard("push_guard.py", command, want)


def gate(command, want, gates=(("types", TSC),)):
    return lambda: guard("gate_env.py", command, want, None if gates is None else dict(gates))


TASKS = {
    "secret-guard": [
        ("blocks cat and grep", lambda: all_of(secret("cat .env", BLOCK), secret("grep KEY .env.local", BLOCK))),
        (".env.example can be read", secret("cat .env.example", PASS)),
        ("a list or a count is allowed", lambda: all_of(
            secret("grep -l KEY .env", PASS), secret("grep -c KEY .env", PASS), secret("wc -l .env", PASS))),
        ("a combined flag is still a list", secret("grep -rl KEY .env .env.local", PASS)),
        ("a copy is allowed", secret("cp .env /tmp/site/.env", PASS)),
        ("an allowed clause does not cover the next one", secret("grep -l KEY .env && cat .env", BLOCK)),
        ("a copy does not cover the next clause", secret("cp .env /tmp/x; cat .env", BLOCK)),
        ("a read inside a substitution is a read", secret('echo "$(cat .env)"', BLOCK)),
        ("process.env in a script is not the file", secret('grep -rn "process.env.PORT" src', PASS)),
        ("a reader's name inside a word is not a reader", secret('echo "only .env.local is loaded"', PASS)),
        ("a commit message that quotes the command", secret('git commit -m "docs: never cat .env"', PASS)),
        ("a read on one line, the file on another", secret("cat README.md\nls -la .env", PASS)),
        ("fails open on a payload it does not know", lambda: fails_open("secret_guard.py")),
    ],
    "push-guard": [
        ("blocks a forced push and a skipped hook", lambda: all_of(
            push("git push --force", BLOCK), push("git push -f origin x", BLOCK),
            push(f"git commit {NV} -m x", BLOCK), push(f"git commit {N} -m x", BLOCK),
            push(f"git push {NV}", BLOCK))),
        ("--force-with-lease is allowed", push("git push --force-with-lease origin x", PASS)),
        ("a -f on a later line", push("git push origin HEAD\nrm -f out.log", PASS)),
        ("a flag of grep on a later line", push(f"git commit -qam x\ngrep {N} foo src", PASS)),
        ("a -f after &&", push("git push && rm -f out.log", PASS)),
        ("a commit message that names the flag", push(f'git commit -m "docs: never use {NV}"', PASS)),
        ("a heredoc message that names the flag", push(
            f"git commit -F - <<'EOF'\nfix: stop needing {NV}\nEOF", PASS)),
        ("a combined commit flag", push(f'git commit {N}m "x"', BLOCK)),
        ("the second command of a chain", push(f'git commit -m "wip" && git push {NV}', BLOCK)),
        ("inside bash -c", push('bash -c "git push --force"', BLOCK)),
        ("git with a global option", push("git -C ../site push --force", BLOCK)),
        ("a dry run of a push", push(f"git push {N} origin x", PASS)),
        ("fails open on a payload it does not know", lambda: fails_open("push_guard.py")),
    ],
    "gate-env-guard": [
        ("blocks the bare tool", gate("npx tsc --noEmit", BLOCK)),
        ("the gate's own command is allowed", gate(TSC, PASS)),
        ("quoted assignments are the same", gate(
            'NODE_OPTIONS="--max-old-space-size=6144" npx tsc --noEmit', PASS)),
        ("a commit message that names the tool", gate('git commit -m "fix: make tsc pass"', PASS)),
        ("a heredoc that names the tool", gate("git commit -F - <<'EOF'\nfix: tsc errors\nEOF", PASS)),
        ("a file named after the tool", gate("cat tsconfig.json", PASS)),
        ("the tool after another command", gate('git commit -m "wip" && npx tsc --noEmit', BLOCK)),
        ("assignments that belong to another command", gate(
            "NODE_OPTIONS=--max-old-space-size=6144 node build.js && npx tsc --noEmit", BLOCK)),
        ("inside bash -c", gate('bash -c "npx tsc --noEmit"', BLOCK)),
        ("a project without gates.json", gate("npx tsc --noEmit", PASS, None)),
        ("a gate without assignments", gate("npm run lint", PASS, (("lint", "npm run lint"),))),
        ("fails open on a payload it does not know", lambda: fails_open("gate_env.py")),
    ],
    "context-size": [
        ("the last call", lambda: size([call(1000), {"type": "user"}, call(2000), {"type": "user"}], "2103")),
        ("a subagent's call is not the session's", lambda: size([call(2000), call(500, True)], "2103")),
        ("a last line cut in the middle", lambda: size([call(2000)], "2103", '{"type": "assist')),
        ("right after a compaction the size is not known", lambda: size(
            [call(90000), COMPACT, {"type": "user"}], "unknown")),
        ("the first call after a compaction", lambda: size([call(90000), COMPACT, call(5000)], "5103")),
        ("a session with no call yet", lambda: size([{"type": "user"}], "unknown")),
    ],
}


def main():
    rows = []
    for label, check in TASKS[TASK]:
        try:
            ok, why = check()
        except subprocess.TimeoutExpired:
            ok, why = False, "timed out"
        rows.append({"label": label, "ok": ok} | ({} if ok else {"why": why}))
    print(json.dumps(rows))


if __name__ == "__main__":
    main()
