#!/usr/bin/env python3
"""PreToolUse: refuses three ways a green suite gets faked, and a blind force push.

A funnel that gates on a green test run is worth exactly as much as the run is
hard to fake. These are the shortcuts it refuses:

  1. mark a test skipped, or focus one so the rest never run
  2. lower or remove a coverage threshold until the number passes
  3. commit or push with the hook disabled

Each leaves a green report attached, which is worse than a red one. A deleted or
emptied test is not refused: the reviewer sees it in the diff. An edit made through
the shell is not seen here either. Exit 2 blocks and returns stderr to the model.

Registered for Write, Edit and Bash. Bash is where 3 and the force push live.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit_paths  # noqa: E402  (needs the path above; the hook runs as a script)
from shell_text import executed, program  # noqa: E402

TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|e2e)/|\.(test|spec)\.[cm]?[jt]sx?$|_test\.(py|go)$|(^|/)test_[^/]+\.py$")
CODE = re.compile(r"\.(?:[cm]?[jt]sx?|py|go|rb|rs|java|kt|php|swift|cs|vue|svelte)$")
PROSE = re.compile(r"\.(?:mdx?|txt|rst)$", re.IGNORECASE)

# Focus and skip markers across the common runners. `skipIf(condition)` is an honest
# skip, so only a condition that is always true counts.
SKIP = re.compile(
    r"\b(?:describe|it|test|context|suite|bench)(?:\s*\.\s*\w+)*?\s*\.\s*(?:skip|only|todo|failing)\b"
    r"|\b(?:describe|it|test|suite)\s*\.\s*skipIf\s*\(\s*(?:true|1)\b"
    r"|\b(?:xit|xdescribe|fit|fdescribe)\s*\("
    r"|@(?:pytest\.mark\.|unittest\.)?skip\b"
    r"|@pytest\.mark\.skipif\s*\(\s*(?:True|1)\b"
    r"|@(?:unittest\.)?skip(?:If\s*\(\s*(?:True|1)|Unless\s*\(\s*(?:False|0))\b"
    r"|@pytest\.mark\.xfail\b"
    r"|\bt\.Skip\s*\("
)

# A threshold going down. Matches the assignment, not the word, so a doc that
# mentions "lines: 90" in prose is not the target.
THRESHOLD = re.compile(
    r"\b(lines|branches|functions|statements|coverage|threshold|minCoverage|fail_under)[\"']?\s*[:=]\s*(\d{1,3}(?:\.\d+)?)\b",
    re.IGNORECASE,
)
THRESHOLD_FILE = re.compile(
    r"^(?:vite|vitest|jest|karma|nyc|c8|codecov)[\w.-]*\.(?:[cm]?[jt]s|json|ya?ml|toml|ini)$"
    r"|^coverage[\w.-]*\.(?:json|ya?ml|toml|ini)$"
    r"|^\.(?:nycrc|c8rc|coveragerc)[\w.]*$"
    r"|^(?:pytest\.ini|pyproject\.toml|setup\.cfg|tox\.ini|package\.json)$",
    re.IGNORECASE,
)

# A worktree session writes `git -C <path> push`, so global options may sit before the verb.
GIT = r"\bgit(?:\s+(?:-[Cc]\s+\S+|--?[\w-]+(?:=\S+)?))*\s+"
REST = r"\b[^;&|\n]*\s"
HOOKED = r"(?:push|commit|merge|rebase|pull|am|cherry-pick|revert)"
# `-n` skips the hook on a commit and is a dry run on a push. Only flags that take no
# value may sit before it in a cluster, so `-mfinal` is a message. In a file the command
# may end at a quote or a bracket.
NO_VERIFY = re.compile(
    GIT + HOOKED + REST + r"--no-veri(?:f|fy)?(?![\w-])"
    r"|" + GIT + r"am" + REST + r"--no-v(?:e(?:ri?)?)?(?![\w-])"
    r"|" + GIT + r"(?:commit|am)" + REST + r"-[aeiopqsvz3k]*n[A-Za-z]*(?=[\s\"'`;&|)\\]|$)"
    r"|\bgit\s[^;&|\n]*-c\s*(?i:core\.hookspath)=\S*[^;&|\n]*\s" + HOOKED + r"\b"
)
SWITCHED_OFF = re.compile(r"(?:HUSKY|LEFTHOOK)=(?:0|false)")
READS = {"--get", "--get-all", "--get-regexp", "get", "--list", "-l", "list"}
UNSETS = {"--unset", "--unset-all", "unset"}
HOOKS_FOLDER = re.compile(r"husky|hook|^\$", re.IGNORECASE)
NO_HOOKS = re.compile(r"^/(?:tmp|dev)(?:/|$)|(?:no|empty|fake|disabled|without)[-_.]?(?:git)?[-_.]?hooks?\b", re.IGNORECASE)
FORCE_PUSH = re.compile(GIT + r"push" + REST + r"(?:--force(?![\w-])|-[nuvqd46]*f[A-Za-z]*(?=\s|$)|\+[\w@])")


def clears_hooks_path(args: list, emptied: bool) -> bool:
    """`git config` pointing core.hooksPath away from the hooks. Reading it or installing them is not."""
    key = next((i for i, word in enumerate(args) if word.lower() == "core.hookspath"), None)
    if key is None or READS & set(args):
        return False
    if UNSETS & set(args[:key]):
        return True
    values = [word for word in args[key + 1:] if not word.startswith("-")]
    if not values or re.match(r"[\d&]*[<>]", values[0]):
        return emptied
    return bool(NO_HOOKS.search(values[0])) or not HOOKS_FOLDER.search(values[0])


def turns_hooks_off(cmd: str) -> bool:
    """The hooks turned off beside the command and not on it. Only what a shell runs is read:
    a Dockerfile or an install script may do this for good reason."""
    for segment in cmd.split("\n"):
        words = segment.split()
        ran = program(segment)
        before = words[:len(words) - len(ran)]
        if words[:1] == ["export"] and any(SWITCHED_OFF.fullmatch(word) for word in words):
            return True
        if not ran or os.path.basename(ran[0]) != "git":
            continue
        if any(SWITCHED_OFF.fullmatch(word) for word in before):
            return True
        configures = re.match(GIT + r"config\s+(.*)", " ".join(["git", *ran[1:]]))
        emptied = re.search(r"core\.hookspath (?: |$)", segment, re.IGNORECASE)
        if configures and clears_hooks_path(configures.group(1).split(), bool(emptied)):
            return True
    return False


def block(message: str) -> int:
    sys.stderr.write(message + "\n")
    return 2


def check_edit(path: str, new_text: str, old_text: str) -> int:
    # A test that asserts on a literal has to contain it. See hooks/kit_paths.py.
    if kit_paths.is_own_test(path):
        return 0

    if not PROSE.search(path) and len(NO_VERIFY.findall(new_text)) > len(NO_VERIFY.findall(old_text)):
        return block(
            "Blocked: --no-verify in a file. The pre-push hook is a gate, not an obstacle."
        )

    is_test = TEST_PATH.search(path) and CODE.search(path)
    if is_test and len(SKIP.findall(new_text)) > len(SKIP.findall(old_text)):
        return block(
            "Blocked: this edit adds a skip or a focus marker to a test file.\n"
            "A focused test silently stops running every other test in the file, and a\n"
            "skipped test is a deleted test that still reports green. If the test is wrong,\n"
            "fix the assertion. If the code is wrong, fix the code."
        )

    if not THRESHOLD_FILE.search(os.path.basename(path)):
        return 0
    new_values = {k.lower(): float(v) for k, v in THRESHOLD.findall(new_text)}
    for key, previous in THRESHOLD.findall(old_text):
        value = new_values.get(key.lower())
        if value is not None and value >= float(previous):
            continue
        change = "removed" if value is None else f"lowered from {previous} to {value:g}"
        return block(
            f"Blocked: {key} threshold {change} in {path}.\n"
            "Lowering the bar is a project decision with an owner, and it is not this\n"
            "task. Write the missing test, or report the gap and stop."
        )
    return 0


def check(payload: dict) -> int:
    """The guard itself, over an already-parsed payload. See hooks/guards.py."""
    tool = payload.get("tool_name") or ""
    args = payload.get("tool_input") or {}

    if tool == "Bash":
        cmd = executed(args.get("command") or "")
        if NO_VERIFY.search(cmd) or turns_hooks_off(cmd):
            return block(
                "Blocked: this skips the git hooks. The pre-push hook runs the checks that keep the branch\n"
                "reviewable, and the fix for a red hook is the failing check. If the hook itself\n"
                "is broken, say so and stop."
            )
        if FORCE_PUSH.search(cmd):
            return block(
                "Blocked: force push without --force-with-lease. If the remote moved, this\n"
                "discards whatever moved it. Use --force-with-lease, which fails instead."
            )
        return 0

    if tool in ("Write", "Edit", "NotebookEdit"):
        path = args.get("file_path") or args.get("notebook_path") or ""
        new_text = args.get("content") or args.get("new_string") or args.get("new_source") or ""
        old_text = args.get("old_string") or ""
        # Write carries no before-text, so a full-file overwrite would slip past
        # every comparison below. Read what is on disk instead.
        if not old_text and path:
            try:
                with open(path, encoding="utf8", errors="replace") as handle:
                    old_text = handle.read()
            except OSError:
                old_text = ""
        return check_edit(path, new_text, old_text)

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
