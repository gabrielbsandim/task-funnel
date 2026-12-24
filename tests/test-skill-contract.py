#!/usr/bin/env python3
"""Every name the skill and the agents pass to each other exists on the other side.

    python3 tests/test-skill-contract.py

Prose is not pinned here: what a rule does to a run is what the evals measure. This
checks what breaks silently at runtime, which is a verdict with no branch, a command
that does not exist, a file nobody shipped, or a probe that does not parse.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# After a compaction Claude Code re-attaches a skill cut at 20,000 characters, and what
# falls past the cut is lost to the session.
LIMIT = 18_500
failures = []
passes = 0


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        return
    failures.append(f"{name}: {detail}")


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def rel(pattern):
    return sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, pattern)))


skill, screen = read("skills/task/SKILL.md"), read("skills/task/screen.md")
prose = {p: read(p) for p in rel("skills/*/*.md") + rel("agents/*.md") + rel("commands/*.md")}

for path in rel("skills/*/SKILL.md"):
    size = len(prose[path].encode())
    check(f"1 {path} survives a compaction whole", size < LIMIT, f"{size} bytes, limit {LIMIT}")

# 2. A subcommand named in prose is one `kit` answers to.
known = set(re.findall(r"^  ([a-z][a-z|-]*)\)", read("scripts/kit"), re.M))
known = {word for group in known for word in group.split("|")}
for path, text in prose.items():
    for command in sorted(set(re.findall(r"`kit ([a-z][a-z-]*)", text) + re.findall(r"^\s*kit ([a-z][a-z-]*)", text, re.M))):
        check(f"2 {path} names `kit {command}`", command in known, "kit has no such subcommand")

# A flag written after it is one its script reads.
script = dict(re.findall(r"^  ([a-z][a-z|-]*)\)[^\n]*?exec \"\$KIT_BIN/([a-z-]+)\"", read("scripts/kit"), re.M))
script = {word: name for group, name in script.items() for word in group.split("|")}
for path, text in prose.items():
    for command, rest in re.findall(r"(?:`|^\s*)kit ([a-z][a-z-]*)([^`\n]*)", text, re.M):
        source = read("scripts/" + script[command]) if command in script else read("scripts/kit")
        for flag in re.findall(r"--[a-z][a-z-]+", rest):
            check(f"2 {path}: `kit {command}` reads {flag}", flag in source, "no script reads it")

# 3. An agent, a sibling file or a gate stage named in prose exists.
for path, text in prose.items():
    for agent in sorted(set(re.findall(r"task-funnel:(funnel-[a-z-]+)", text))):
        check(f"3 {path} dispatches {agent}", os.path.isfile(os.path.join(ROOT, "agents", agent + ".md")), "no such agent")
for name in set(re.findall(r"`([a-z]+\.md)`", skill)):
    check(f"3 SKILL.md sends the session to {name}", os.path.isfile(os.path.join(ROOT, "skills/task", name)), "no such file")
stages = json.loads(read("templates/funnel.config.json"))["stages"]
for stage in set(re.findall(r"kit gate ([a-z_]+)", skill)):
    check(f"3 the template defines the stage {stage}", stage in stages, sorted(stages))

# 4. The risk lane settles the premise before it writes a spec, in one file it reads.
spec = skill[skill.index("## 2. The spec"):skill.index("## 3. The code")]
premise = read("skills/task/premise.md")
check("4 the risk lane reads premise.md before the spec", "read `premise.md`" in spec, "gone")
check("4 the premise has its five questions", len(re.findall(r"^\d\. \*\*", premise, re.M)) == 5, premise[:200])
check("4 what is the user's to decide stops the task", "**Something is theirs to decide**" in spec, "gone")

# 5. The tags that cross from reviewer to verifier to skill.
for path in ("agents/funnel-reviewer.md", "agents/funnel-verifier.md", "skills/task/SKILL.md"):
    for tag in ("SPEC-MANDATED", "PRE-EXISTING"):
        check(f"5 {path} knows {tag}", tag in read(path), "the tag stops here")
for word in ("REAL", "REFUTED"):
    check(f"5 the verifier returns {word} and the skill acts on it",
          word in read("agents/funnel-verifier.md") and word in skill, "one side is missing")

# An agent is dispatched by its name, and a reader without a shell cannot reproduce anything.
for path in rel("agents/*.md"):
    head = read(path).split("---")[1]
    name = re.search(r"^name: (\S+)", head, re.M).group(1)
    check(f"5 {path} is named after its file", path == f"agents/{name}.md", name)
for path in ("agents/funnel-reviewer.md", "agents/funnel-verifier.md"):
    tools = re.search(r"^tools: (.*)", read(path), re.M).group(1).split(", ")
    check(f"5 {path} can read and run", {"Read", "Grep", "Glob", "Bash"} <= set(tools), tools)

# 6. One probe measures a screen, and the skill is what runs it.
task, screen = read("skills/task/SKILL.md"), read("skills/task/screen.md")
check("6 the skill opens a changed screen before the commit", "kit screens --probe" in task.split("## 4.")[0], "gone")
check("6 on the direct lane too", "on the direct and risk lanes,\n`kit screens --probe`" in task, "gone")
check("6 and then uses it once", "## Then use it once" in screen, "gone")
check("6 the probe ships", os.path.exists(os.path.join(ROOT, "scripts/screen-probe.mjs")), "missing")

print(f"{passes} passed, {len(failures)} failed")
for line in failures:
    print(f"  FAIL {line}")
sys.exit(1 if failures else 0)
