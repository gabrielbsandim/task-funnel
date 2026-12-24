#!/usr/bin/env python3
"""PreToolUse on Bash: refuses a gate's tool run without the environment the gate gives it.

A repository that needs `NODE_OPTIONS=--max-old-space-size=6144` for its type check
writes it into the gate's `cmd`, and `kit gate` runs it that way. An agent checking
its own work runs the bare tool instead, `npx tsc --noEmit`, which dies for memory
after a minute and reads as a defect in the change. Measured in the repository the
funnel was built on, 2026-10-08 to 2026-10-19: no `kit gate` run ran out of memory
after the gate got its heap, and 18 bare `tsc` runs did.

So for every gate whose `cmd` starts with variable assignments, a command that runs
the same tool without them is refused, naming the gate to run instead. A gate with no
assignments constrains nothing, and nothing else is read.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_text import executed, program  # noqa: E402

ASSIGN = re.compile(r"^\s*((?:[A-Z_][A-Z0-9_]*=\S+\s+)+)(.*)$")
RUNNERS = {"npx", "bunx"}
MANAGERS = {"npm", "pnpm", "yarn", "bun"}
INTERPRETERS = {"node", "python", "python3", "bash", "sh", "ruby"}
# Flags of a package manager that take a value, so the value is not read as the script.
VALUED = {"--filter", "-F", "-C", "--dir", "--prefix", "--workspace", "--cwd"}
RUN = {"run", "run-script"}
EXEC = {"exec", "dlx", "x"}


def checkouts(cwd: str) -> list:
    path = os.path.abspath(cwd)
    while True:
        dotgit = os.path.join(path, ".git")
        if os.path.isdir(dotgit):
            return [path]
        if os.path.isfile(dotgit):
            try:
                gitdir = open(dotgit).read().split("gitdir:", 1)[1].strip()
            except (OSError, IndexError):
                return [path]
            return [path, os.path.dirname(os.path.normpath(os.path.join(gitdir, "..", "..")))]
        parent = os.path.dirname(path)
        if parent == path:
            return []
        path = parent


def gates(cwd: str) -> dict:
    for root in checkouts(cwd):
        try:
            with open(os.path.join(root, ".claude", "funnel.config.json")) as fh:
                return json.load(fh).get("gates") or {}
        except (OSError, ValueError, AttributeError):
            continue
    return {}


def past_flags(words: list) -> list:
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] in VALUED else words[1:]
    return words


def identity(words: list):
    """(kind, name) of what a command runs, or None. kind is "script" for a package
    script, "bin" for a program, and "either" where the manager accepts both."""
    if not words:
        return None
    name, rest = os.path.basename(words[0]), past_flags(words[1:])
    if name in RUNNERS:
        return ("bin", os.path.basename(rest[0])) if rest else None
    if name in INTERPRETERS:
        return ("bin", os.path.basename(rest[0])) if rest else None
    if name not in MANAGERS:
        return "bin", name
    if not rest:
        return None
    verb, after = rest[0], past_flags(rest[1:])
    if verb in RUN:
        return ("script", after[0]) if after else None
    if verb in EXEC:
        return ("bin", os.path.basename(after[0])) if after else None
    if verb in ("test", "t"):
        return "script", "test"
    return None if name == "npm" else ("either", verb)


def same(one, other) -> bool:
    return bool(one and other) and one[1] == other[1] and (one[0] == other[0] or "either" in (one[0], other[0]))


def constrained(gate_cmd: str):
    """(the assignments, what they are for), or None."""
    match = ASSIGN.match(gate_cmd or "")
    if not match:
        return None
    first = executed(match.group(2)).split("\n")[0]
    tool = identity(program(first))
    return (match.group(1).split(), tool) if tool else None


def check(payload: dict) -> int:
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    run = executed(cmd)
    if not run or re.search(r"\bkit\s+gate\b", run):
        return 0
    for name, gate in gates(payload.get("cwd") or os.getcwd()).items():
        found = constrained((gate or {}).get("cmd"))
        if not found:
            continue
        assigns, wanted = found
        ran = any(same(wanted, identity(program(segment))) for segment in run.split("\n"))
        if not ran or all(a in run for a in assigns):
            continue
        tool = wanted[1]
        sys.stderr.write(
            f"Blocked: this repository's `{name}` gate runs {tool} with {' '.join(assigns)},\n"
            f"and without it {tool} fails here for reasons that are not the change. Run the\n"
            f"gate instead, which also leaves a receipt: kit gate --gates {name}\n"
        )
        return 2
    return 0


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    if "hook_event_name" not in payload and "tool_name" not in payload:
        import host
        return host.run_guard(check, payload, sys.argv[1] if len(sys.argv) > 1 else "PreToolUse")
    return check(payload)


if __name__ == "__main__":
    sys.exit(main())
