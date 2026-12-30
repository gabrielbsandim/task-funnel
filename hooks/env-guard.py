#!/usr/bin/env python3
"""PreToolUse on Bash: blocks the usual commands that print a secret-bearing file.

A permission deny rule on Read(**/.env*) covers the file tool. It does not cover
the shell, which is the path that actually leaks: `cat .env`, `grep KEY .env.local`,
`source .env.prod`. In the setup this was written for, a database password reached
fifteen session transcripts exactly that way, and no deny rule was violated.

Two families of file are covered:

  `.env` and its variants, but never `.env.example` / `.sample` / `.template`.
  Agent config files that hold credentials inline: `.claude.json` and `.mcp.json`
  carry an `env` block per MCP server, and that is where a token ends up when
  somebody registers a server with `--env TOKEN=...`. Found by reading one:
  a HubSpot private-app token sat in plain text in `~/.claude.json`, outside
  every deny rule, because the rules were written for `.env` and nothing else.

The lookbehind on DOTENV is the whole trick. Without it, `process.env.TIMEOUT` in
a source file matches the pattern and every script that reads an environment
variable gets blocked, which is how a guard gets disabled within a day. The second one
covers a search for that code, which escapes the dot: 18 of 26 blocks in 15 days.

It is a net for the ordinary slip, not a wall: `python3 -c "open('.env')"` passes. The
sandbox and a Read() deny rule are the wall.

Exit 2 blocks and returns stderr to the model as a correction.

How much a repository trusts the agent with its environment is the user's call, not
this guard's, and it differs per repository: a personal project where the agent
editing `.env` saves real time, and an employer repository where it must never.
`KIT_ENV_ACCESS=open` in the repository's `.claude/settings.local.json` `env` block
(or in the environment) stops this guard covering `.env*` there. Agent config files
stay covered either way, because they hold the tokens of every MCP server on the
machine and belong to no single repository. `kit env-access` sets and reports it.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shell_text import executed  # noqa: E402

# Utilities that print file contents. The word boundaries are not decoration:
# without them `od` matches inside "modo", `nl` inside "only" and `cut` inside
# "shortcut", so any sentence near a covered filename blocks. That stayed
# invisible while only `.env` was covered, because prose rarely sits beside it,
# and surfaced the hour `.claude.json` joined the list.
READERS = (
    r"(?<![\w.-])(cat|bat|less|more|head|tail|nl|od|xxd|strings|grep|rg|egrep|fgrep|awk|sed|cut"
    r"|sort|uniq|tee|base64|jq|yq|printenv|env|diff|paste|dd|perl)(?![\w-])"
)
# `cp` and `mv` were in that list until 0.9.10 and are deliberately not. This guard
# exists for one property, stated in the docstring: contents do not enter context.
# A copy prints nothing, so blocking it bought no confidentiality and cost the
# ordinary case, which is moving an untracked `.env.lens` into a fresh worktree so
# the browser lens can start. That blocked, the lens never ran, and the review
# shipped without the half that opens the screen. Secret sprawl on disk is a real
# risk and is a different one: it belongs to a rule about where a file may land,
# not to a rule about what reaches the transcript.
# .env, .env.local, .env.prod, but never .env.example / .sample / .template / .dist.
DOTENV = r"(?<![\w.])(?<!\w\\)\.env(?:rc)?(?![\w.-]*(?:example|sample|template|dist))(?:\.[A-Za-z0-9_-]+)*\b"
# Agent config that carries an inline `env` block per MCP server.
AGENTCFG = r"(?<![\w.])(?:\.(?:claude|mcp)|mcp_config)\.json\b"
ENVFILE = r"(?:" + DOTENV + r"|" + AGENTCFG + r")"
GREP = r"(grep|egrep|fgrep|rg)"
# Legitimate shapes that load a .env without printing it.
ALLOW = [
    r"vercel\s+env\s+pull",
    r"--env-file[= ]",
    r"dotenv\s+-e",
    r"DOTENV_CONFIG_PATH=",
    # -c, -l, -q and grep's -L all suppress the matched line, so they reveal no value, while
    # ripgrep's -L follows links. A letter that takes a value ends the cluster. The flag is
    # matched anywhere in a short cluster because `grep -rl` is how the list actually gets
    # asked for, and `grep\s+-l\b` did not match it: the allowance existed and the command
    # blocked anyway. Uppercase -C is context and is deliberately not in the class.
    #
    # Only other flags may sit between the tool and the flag. An earlier version wrote the
    # gap as `[^|;&]*?`, which let `grep $(cat .env) -l x` satisfy the allowance and read
    # the file through the substitution the allowance was never about.
    r"\b(?:grep|egrep|fgrep)\b(\s+-[A-Za-z-]+)*\s+-(?:(?![ABCDdefm])[A-Za-z])*[clLq][A-Za-z]*\b",
    r"\brg\b(\s+-[A-Za-z-]+)*\s+-(?:(?![ABCEMTdefgjmrt])[A-Za-z])*[clq][A-Za-z]*\b",
    r"\b" + GREP + r"\b(\s+-[A-Za-z-]+)*\s+--(count|files-with-matches|files-without-match|quiet|silent)\b",
    r"\bwc\s+(-[A-Za-z]+\s+)*-[A-Za-z]*l\b",
]
# A substitution runs its own command with its own output, so an allowance granted to the
# outer command says nothing about it.
SUBSTITUTION = r"\$\(|`|<\("


EXCLUDE = re.compile(r"\s(?:--exclude(?:-dir)?[= ]|(?:-g|--glob)[= ]!)\S+")
# grep flags that take a value, glued to it or in the next word.
VALUED = re.compile(r"-[A-Za-z]*?([ABCDdefm])(.*)")
RG_VALUED = re.compile(r"-[A-Za-z]*?([ABCEMTdefgjmrt])(.*)")
LONG_VALUED = {"--regexp", "--file", "--include", "--max-count", "--context", "--after-context",
               "--before-context", "--glob", "--iglob", "--type", "--type-not", "--replace"}


def segments(cmd: str) -> list:
    """One entry per command the shell runs, without what is only text.

    ALLOW used to be tested against the whole command, so `grep -l x && cat .env`
    presented one allowed clause and carried a second that read the file.
    """
    return [EXCLUDE.sub(" ", s) for s in executed(cmd, whole=True).split("\n")]


def valued(word: str, ripgrep: bool) -> tuple:
    """The flag in this word that takes a value, and whether the value is glued to it."""
    if word.startswith("--"):
        name, glued, _ = word.partition("=")
        return (name, bool(glued)) if name in LONG_VALUED else ("", False)
    found = (RG_VALUED if ripgrep else VALUED).fullmatch(word)
    return ("-" + found.group(1), bool(found.group(2))) if found else ("", False)


def without_pattern(segment: str) -> str:
    """The segment with a grep's pattern taken out: `ls | grep .env` reads no such file."""
    words = segment.split()
    if not words or not re.fullmatch(GREP, os.path.basename(words[0])):
        return segment
    ripgrep = os.path.basename(words[0]) == "rg"
    flags, operands, named, index = words[:1], [], False, 1
    while index < len(words):
        word, index = words[index], index + 1
        if word == "--":
            operands += words[index:]
            break
        if not word.startswith("-"):
            operands.append(word)
            continue
        flag, glued = valued(word, ripgrep)
        named = named or flag in ("-e", "-f", "--regexp", "--file")
        value = words[index:index + 1] if flag and not glued else []
        index += len(value)
        if flag == "--regexp":
            continue
        if flag == "-e":
            flags += [word[:word.index("e")]] if word.index("e") > 1 else []
            continue
        flags += [word, *value]
    # After `--` a file may be named like a flag, and must not pass for one.
    files = operands if named else operands[1:]
    return " ".join(flags + [re.sub(r"^-", "./-", name) for name in files])


def checkouts(cwd: str) -> list:
    """The checkout holding cwd and, for a linked worktree, the main checkout too:
    `settings.local.json` is untracked, so a worktree never has its own copy."""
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
            common = os.path.normpath(os.path.join(gitdir, "..", ".."))
            return [path, os.path.dirname(common)]
        parent = os.path.dirname(path)
        if parent == path:
            return []
        path = parent


def access(payload: dict) -> str:
    value = os.environ.get("KIT_ENV_ACCESS")
    if value:
        return value.lower()
    for root in checkouts(payload.get("cwd") or os.getcwd()):
        for name in ("settings.local.json", "settings.json"):
            try:
                with open(os.path.join(root, ".claude", name)) as fh:
                    value = (json.load(fh).get("env") or {}).get("KIT_ENV_ACCESS")
            except (OSError, ValueError, AttributeError):
                continue
            if value:
                return str(value).lower()
    return "guarded"


def check(payload: dict) -> int:
    """The guard itself, over an already-parsed payload.

    Split out from main so hooks/guards.py can run all three guards in one
    interpreter. Three separate hook registrations paid three interpreter
    startups on every Bash call, measured at 13 ms each, to answer no.
    """
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if not cmd:
        return 0
    if re.search(r"\benv-access\s+open\b", cmd):
        sys.stderr.write(
            "Blocked: opening a repository's environment to the agent is the user's decision,\n"
            "so the agent never grants it to itself. Ask the user to run it with the ! prefix:\n"
            "  ! kit env-access open\n"
        )
        return 2
    covered = AGENTCFG if access(payload) == "open" else ENVFILE
    if not re.search(covered, cmd):
        return 0
    risky = [
        s
        for s in map(without_pattern, segments(cmd))
        if re.search(covered, s)
        and not (not re.search(SUBSTITUTION, s) and any(re.search(p, s) for p in ALLOW))
    ]
    if not risky:
        return 0
    if any(
        re.search(READERS + r"[^|;&]*" + covered, s)
        or re.search(r"^\s*(source|\.)\s+\S*" + covered, s)
        or re.search(r"<\s*\S*" + covered, s)
        for s in risky
    ):
        sys.stderr.write(
            "Blocked: the contents of a secret-bearing file do not enter context, and that\n"
            "covers .env* as well as .claude.json and .mcp.json, which hold an env block per\n"
            "MCP server. A value read into a transcript stays in that transcript, and rotating\n"
            "it later does not remove it. Read .env.example for the shape, ask the user for the\n"
            "value, or run a script that reads the variable without printing it. To list keys\n"
            "without values, grep -c, grep -l or wc -l are allowed. Whether this repository\n"
            "trusts the agent with .env is the user's decision (`kit env-access`), not yours.\n"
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
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import host
        return host.run_guard(check, payload, sys.argv[1] if len(sys.argv) > 1 else "PreToolUse")
    return check(payload)


if __name__ == "__main__":
    sys.exit(main())
