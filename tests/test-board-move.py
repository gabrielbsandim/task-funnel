#!/usr/bin/env python3
"""What `kit board` sends to the tracker, with `gh` stubbed.

    python3 tests/test-board-move.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOVE = os.path.join(KIT, "scripts", "board-move")
BOARD = {"provider": "github-projects-v2", "owner": "o", "repo": "r", "projectId": "PROJECT",
         "statusFieldId": "FIELD", "columns": {"in_progress": "COL-PROGRESS", "in_review": "COL-REVIEW"}}
# Answers by what the call asks, and logs each call on one line.
GH = r"""#!/bin/sh
printf '%s' "$*" | tr '\n' ' ' >> "$LOG"; echo >> "$LOG"
case "$*" in
  *projectItems*) [ -n "$ON_BOARD" ] && echo ITEM; exit 0 ;;
  *"issue(number"*) echo CONTENT ;;
  *addProjectV2ItemById*) echo NEW-ITEM ;;
  *"api user"*) echo me ;;
  *"issue view"*) echo "$ASSIGNED" ;;
esac
"""
passes, failures = 0, []


def check(name, ok, detail=""):
    global passes
    if ok:
        passes += 1
        return
    failures.append(f"{name}: {detail}")


root = tempfile.mkdtemp(prefix="kit-board-")
log = os.path.join(root, "gh.log")
board = os.path.join(root, ".claude/board.json")


def move(*args, on_board="1", assigned=""):
    open(log, "w").close()
    env = {**os.environ, "PATH": root + "/bin:" + os.environ["PATH"], "LOG": log, "ON_BOARD": on_board, "ASSIGNED": assigned}
    out = subprocess.run([MOVE, *args], cwd=root, env=env, capture_output=True, text=True)
    return out.returncode, out.stdout + out.stderr, open(log).read()


try:
    subprocess.run(["git", "init", "-q", "-b", "main", root], check=True)
    os.makedirs(root + "/bin")
    os.makedirs(root + "/.claude")
    with open(root + "/bin/gh", "w") as fh:
        fh.write(GH)
    os.chmod(root + "/bin/gh", 0o755)

    code, out, calls = move("in_review", "--issue", "7")
    check("no board file is not an error", code == 0 and calls == "" and "skipping" in out, out + calls)

    with open(board, "w") as fh:
        json.dump(BOARD, fh)
    code, out, calls = move("in_progress", "--issue", "7")
    update = next((c for c in calls.splitlines() if "updateProjectV2ItemFieldValue" in c), "")
    check("in_progress sends its column", code == 0 and "value=COL-PROGRESS" in update, out + calls)
    check("to the item, field and project the config names",
          all(w in update for w in ("item=ITEM", "field=FIELD", "project=PROJECT")), update)
    check("the item is looked up in that project", 'project.id=="PROJECT"' in calls, calls)
    check("and an issue with no owner is assigned", "--add-assignee me" in calls, calls)

    code, out, calls = move("in_progress", "--issue", "7", assigned="somebody")
    check("an owner is left alone", code == 0 and "--add-assignee" not in calls and "somebody" in out, out + calls)

    code, out, calls = move("in_review", "--issue", "7")
    check("in_review sends its own column", code == 0 and "value=COL-REVIEW" in calls, calls)
    check("and assigns nobody", "--add-assignee" not in calls, calls)

    code, out, calls = move("in_progress", "--issue", "7", on_board="")
    check("an issue off the board is added first", "content=CONTENT" in calls and "item=NEW-ITEM" in calls, calls)

    code, out, calls = move("done", "--issue", "7")
    check("an unknown column stops before any call", code == 1 and calls == "" and "in_progress, in_review" in out, out + calls)

    code, out, calls = move("in_review", "--issue", "0")
    check("no issue moves nothing", code == 0 and calls == "", out + calls)
    code, out, calls = move("in_review")
    check("a missing --issue is an error", code == 1 and calls == "", out + calls)
finally:
    shutil.rmtree(root, ignore_errors=True)

print(f"{passes} passed, {len(failures)} failed")
for line in failures:
    print(f"  FAIL {line}")
sys.exit(1 if failures else 0)
