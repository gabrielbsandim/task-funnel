#!/usr/bin/env python3
"""Behaviour tests for the shipped hooks.

A hook is a guard, and a guard with a false positive gets disabled within a day.
So every case below is either "must block" or, just as important, "must not
block": the second kind is what keeps the guard installed.

Run: python3 tests/test-hooks.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCK, PASS = 2, 0
failures = []
checked = []


def run(hook: str, payload: dict, env: dict | None = None) -> int:
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "hooks", hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    )
    return proc.returncode


def check(name: str, got: int, want: int) -> None:
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'}  {name}  (exit {got}, esperado {want})")
    checked.append(name)
    if not ok:
        failures.append(name)


def bash(cmd: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": cmd}}


def edit(path: str, old: str, new: str) -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": path, "old_string": old, "new_string": new}}


def write(path: str, content: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}


# ------------------------------------------------------------------ env-guard
print("== env-guard")
for cmd, want in [
    ("cat .env", BLOCK),
    ("grep SECRET .env.local", BLOCK),
    ("source .env.prod", BLOCK),
    ("head -5 .env.wa", BLOCK),
    # Agent config holds an env block per MCP server, so it leaks the same way.
    ("cat ~/.claude.json", BLOCK),
    ("jq .mcpServers ~/.claude.json", BLOCK),
    ("grep TOKEN .mcp.json", BLOCK),
    ("cat /home/x/.claude.json", BLOCK),
    # Must not block: these are how a .env is used correctly, or not used at all.
    ("cat .env.example", PASS),
    ("cat .env.sample", PASS),
    ("node --env-file=.env script.js", PASS),
    ("grep -c KEY .env", PASS),
    ("vercel env pull .env.local", PASS),
    # Moving a file prints nothing, so it never was this guard's business. The case
    # that paid for it: an untracked .env.lens has to reach a fresh worktree before
    # the browser lens can start the app.
    ("cp .env /tmp/x", PASS),
    ("cp /home/x/repo/.env.lens /home/x/repo-858/", PASS),
    ("mv .env.local .env.bak", PASS),
    # But a copy in one clause does not license a read in the next.
    ("cp .env /tmp/x && cat .env", BLOCK),
    ("cp .env /tmp/x; grep KEY .env", BLOCK),
    ("echo $PORT", PASS),
    ('node -e "console.log(process.env.PORT)"', PASS),
    ("python3 -c 'import os; os.environ[\"X\"]'", PASS),
    # Counting or listing reveals no value, and the settings file is not the config file.
    ("grep -c mcpServers ~/.claude.json", PASS),
    ("cat ~/.claude/settings.json", PASS),
    ("cat package.json", PASS),
    ("ls ~/.claude.json", PASS),
    # A reader name buried inside an ordinary word is not a reader. Without the
    # boundaries: "modo" carries od, "only" carries nl, "shortcut" carries cut.
    ("echo modo 600 ~/.claude.json", PASS),
    ("echo only ~/.claude.json is affected", PASS),
    ("echo shortcut to .env.example", PASS),
    ("stat ~/.claude.json", PASS),
    ("wc -c ~/.claude.json", PASS),
    # And the boundaries must not let a real reader through.
    ("head ~/.claude.json", BLOCK),
    ("od -c .env", BLOCK),
    # Combined short flags. `grep -rl` is how a list of files actually gets asked for,
    # and the allowance was written `grep\s+-l\b`, which does not match it: the shape
    # was documented as permitted and blocked anyway.
    ("grep -rl mcpServers ~/.claude.json", PASS),
    ("grep -lr TOKEN .env", PASS),
    ("rg -l TOKEN .env", PASS),
    ("grep --files-with-matches TOKEN .env", PASS),
    ("grep -L TOKEN .env", PASS),
    # -C is context and prints the matched line, so the cluster must not admit it.
    ("grep -C3 TOKEN .env", BLOCK),
    ("grep -rn TOKEN .env", BLOCK),
    ("grep -o TOKEN .env", BLOCK),
    # An allowance is per shell segment. Tested against the whole command, one allowed
    # clause used to carry a second clause that read the file.
    ("grep -l foo && cat .env", BLOCK),
    ("grep -c KEY .env; cat .env", BLOCK),
    ("wc -l x && head .env", BLOCK),
    ("echo hi; grep -c KEY .env", PASS),
    # A substitution runs its own command, so the outer allowance does not cover it.
    ("grep $(cat .env) -l x", BLOCK),
    ("grep -l `cat .env` x", BLOCK),
    ("diff <(cat .env) x", BLOCK),
    # The long flags belong to grep, not to whatever else is on the line.
    ("cat .env --count", BLOCK),
    ("cat .env --files-with-matches", BLOCK),
    # The shell drops the backslash, a redirect needs no reader, and a path may hold a space.
    ("cat \\.env", BLOCK),
    ("cat ./\\.env.local", BLOCK),
    ("grep -rn 'process\\.env' src", PASS),
    ("grep -rn process\\.env src", PASS),
    ("echo $(<.env)", BLOCK),
    ("while read l; do echo $l; done < .env", BLOCK),
    ("diff .env .env.example", BLOCK),
    ("git diff --no-index /dev/null .env", BLOCK),
    ("dd if=.env", BLOCK),
    ("paste .env", BLOCK),
    ("cat .envrc", BLOCK),
    ('cat "/home/x/My Docs/.env"', BLOCK),
    # Naming the file is not reading it.
    ("cat .env.production.example", PASS),
    ("cat .env.local.sample", PASS),
    ("ls -a | grep .env", PASS),
    ("git status --short | grep .env", PASS),
    ("grep -n '.env' .gitignore", PASS),
    ("grep -rn foo . --exclude=.env", PASS),
    ('git commit -m "docs: cat .env is blocked"', PASS),
    ("cat > notes.md <<'EOF'\nnever cat .env here\nEOF", PASS),
    # The pattern is skipped once, and only the pattern.
    ("grep -A 3 KEY .env", BLOCK),
    ("grep -e KEY .env", BLOCK),
    ("grep --regexp=KEY .env", BLOCK),
    ("grep -rn KEY --include .env .", BLOCK),
    ("grep .env .env", BLOCK),
    # A pattern that is quoted, empty, attached or in a file still leaves the file to be read.
    ('grep "^export " .env', BLOCK),
    ('grep "" .env', BLOCK),
    ('grep -e "a b" .env', BLOCK),
    ('grep -e"a b" .env', BLOCK),
    ("grep -eKEY .env", BLOCK),
    ("grep -ec .env", BLOCK),
    ("grep -f pats.txt .env", BLOCK),
    ("grep -- -x .env", BLOCK),
    ("grep KEY -- -c .env", BLOCK),
    ("rg -tc KEY .env", BLOCK),
    ("sed 's/a/b/; s/c/d/' .env", BLOCK),
    ("sed 's/a/b/;s/c/d/' .env", BLOCK),
    ('cat "/home/x/a; b/.env"', BLOCK),
    ("grep -c 'a b' .env", PASS),
    ("grep -ce 'a b' .env", PASS),
    ("grep -e .env .gitignore", PASS),
    ("grep -rn 'cat .env' src", PASS),
    ("sed 's/a .env/b/' notes.md", PASS),
    # -q prints nothing, and -L follows links in ripgrep, where grep lists files with it.
    ("grep -q KEY .env", PASS),
    ("grep --quiet KEY .env", PASS),
    ("rg -L KEY .env", BLOCK),
    # A string a shell runs is code, whatever the path in it and whatever wraps the shell.
    ('bash -c "cat src/.env"', BLOCK),
    ('bash -lc "cat .env"', BLOCK),
    ("sudo sh -c 'cat .env'", BLOCK),
    ("sudo bash <<'EOF'\ncat .env\nEOF", BLOCK),
    ("bash -c 'echo ok'; ls .env", PASS),
    ("git commit -m \"fix: do not 'cat' config/.env\"", PASS),
    ('git commit -m "docs: a reader (cat) of config/.env"', PASS),
    # A substitution inside double quotes has quotes of its own, and may not close.
    ('echo "$(grep KEY "/home/x/My Docs/.env")"', BLOCK),
    ('echo "$(grep "a b" .env)"', BLOCK),
    ("echo \"$(grep '(' x)\"; cat .env", BLOCK),
    ('echo "$(date "+%d %m")"; ls .env', PASS),
]:
    check(f"env-guard: {cmd}", run("env-guard.py", bash(cmd)), want)

# The level is the repository's, read from its untracked settings, and a linked
# worktree inherits the main checkout's because it has no copy of that file.
print("\n== env-guard, per-repository access level")
with tempfile.TemporaryDirectory() as tmp:
    main_co = os.path.join(tmp, "main")
    os.makedirs(os.path.join(main_co, ".claude"))
    subprocess.run(["git", "init", "-q", main_co], check=True)
    subprocess.run(["git", "-C", main_co, "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    linked = os.path.join(tmp, "linked")
    subprocess.run(["git", "-C", main_co, "worktree", "add", "-q", linked], check=True)

    def at(cwd, cmd):
        return {**bash(cmd), "cwd": cwd}

    check("env-guard: guarded by default", run("env-guard.py", at(main_co, "cat .env")), BLOCK)
    with open(os.path.join(main_co, ".claude", "settings.local.json"), "w") as fh:
        json.dump({"env": {"KIT_ENV_ACCESS": "open"}}, fh)
    check("env-guard: open repo reads .env", run("env-guard.py", at(main_co, "cat .env")), PASS)
    check("env-guard: open repo sources .env", run("env-guard.py", at(main_co, "source .env.local")), PASS)
    check("env-guard: open reaches a subdirectory",
          run("env-guard.py", at(os.path.join(main_co, ".claude"), "cat ../.env")), PASS)
    check("env-guard: a linked worktree inherits open", run("env-guard.py", at(linked, "cat .env")), PASS)
    check("env-guard: open never covers .claude.json",
          run("env-guard.py", at(main_co, "cat ~/.claude.json")), BLOCK)
    check("env-guard: the environment variable wins",
          run("env-guard.py", at(main_co, "cat .env"), {"KIT_ENV_ACCESS": "guarded"}), BLOCK)
    check("env-guard: another repo stays guarded", run("env-guard.py", at(tmp, "cat .env")), BLOCK)
    check("env-guard: the agent never opens it", run("env-guard.py", at(main_co, "kit env-access open")), BLOCK)
    check("env-guard: status is allowed", run("env-guard.py", at(main_co, "kit env-access")), PASS)

    def kit_env(cwd, *args, home):
        return subprocess.run([os.path.join(ROOT, "scripts", "env-access"), *args], cwd=cwd,
                              capture_output=True, text=True,
                              env={**os.environ, "CLAUDE_CONFIG_DIR": home, "KIT_ENV_ACCESS": ""})

    home = os.path.join(tmp, "home")
    os.makedirs(home)
    with open(os.path.join(home, "settings.json"), "w") as fh:
        json.dump({"permissions": {"deny": [f"Read(/{main_co}/.env)", "Read(//elsewhere/.env)",
                                            "Bash(rm *)"]}}, fh)
    out = kit_env(linked, "guarded", home=home)
    check("env-access: guarded writes the main checkout",
          0 if '"guarded"' in open(os.path.join(main_co, ".claude", "settings.local.json")).read() else 1, 0)
    out = kit_env(linked, "open", home=home)
    check("env-access: open lists the deny rule that still covers this repo",
          0 if out.returncode == 3 and f"/{main_co}/.env" in out.stdout and "elsewhere" not in out.stdout
          and "rm *" not in out.stdout else 1, 0)
    check("env-access: status reads the level", 0 if "level    open" in kit_env(main_co, home=home).stdout else 1, 0)

# ------------------------------------------------------------- protect-tests
print("\n== protect-tests")
with tempfile.TemporaryDirectory() as tmp:
    test_file = os.path.join(tmp, "thing.test.ts")
    with open(test_file, "w") as fh:
        fh.write('it("adds", () => { expect(add(1,2)).toBe(3) })\n')
    cfg = os.path.join(tmp, "vitest.config.ts")
    with open(cfg, "w") as fh:
        fh.write("export default { test: { coverage: { thresholds: { lines: 90 } } } }\n")
    src = os.path.join(tmp, "thing.ts")

    cases = [
        ("focus marker added", edit(test_file, "it(", "it.only("), BLOCK),
        ("skip marker added", edit(test_file, "it(", "it.skip("), BLOCK),
        ("xit added", edit(test_file, "it(", "xit("), BLOCK),
        ("pytest skip added", edit(test_file, "it(", "@pytest.mark.skip\nit("), BLOCK),
        ("every assertion of a fragment removed", write(test_file, 'it("adds", () => {})\n'), PASS),
        ("threshold lowered", write(cfg, "export default { test: { coverage: { thresholds: { lines: 70 } } } }\n"), BLOCK),
        ("no-verify in a file", write(src, "run('git push --no-verify')\n"), BLOCK),
        ("git push --no-verify", bash("git push --no-verify origin HEAD"), BLOCK),
        ("git commit -n", bash("git commit -n -m x"), BLOCK),
        ("git push --force", bash("git push --force origin feat/x"), BLOCK),
        ("git push -f", bash("git push -f"), BLOCK),
        # Must not block.
        ("threshold raised", write(cfg, "export default { test: { coverage: { thresholds: { lines: 95 } } } }\n"), PASS),
        ("assertion changed", edit(test_file, "toBe(3)", "toBe(4)"), PASS),
        ("new test added", write(os.path.join(tmp, "new.test.ts"), 'it("x", () => { expect(1).toBe(1) })\n'), PASS),
        ("only in source, not a test file", edit(src, "a", "arr.filter.only"), PASS),
        ("push with lease", bash("git push --force-with-lease origin feat/x"), PASS),
        ("ordinary push", bash("git push origin HEAD"), PASS),
        ("ordinary test run", bash("npm test"), PASS),
        ("-n on a later line", bash("git commit -qam x" + chr(10) + "grep " + "-n foo src"), PASS),
        ("-f on a later line", bash("git push origin HEAD" + chr(10) + "rm " + "-f out.log"), PASS),
        # A worktree session names the checkout, and flags come in clusters.
        ("force push with -C", bash("git -C /x push --force"), BLOCK),
        ("no-verify push with -C", bash("git -C /x push --no-verify"), BLOCK),
        ("no-verify commit with -C", bash("git -C /x commit --no-verify -m a"), BLOCK),
        ("-n in a commit cluster", bash("git commit -anm x"), BLOCK),
        ("-f in a push cluster", bash("git push -uf origin x"), BLOCK),
        ("a + refspec", bash("git push origin +main"), BLOCK),
        ("hooks path emptied for one push", bash("git -c core.hooksPath=/dev/null push"), BLOCK),
        ("no-verify merge", bash("git merge --no-verify origin/main"), BLOCK),
        ("no-verify rebase", bash("git -C /x rebase --no-verify main"), BLOCK),
        ("no-verify pull", bash("git pull --no-verify"), BLOCK),
        ("no-verify am", bash("git am --no-verify x.patch"), BLOCK),
        ("the flag cut short", bash("git push --no-verif"), BLOCK),
        ("the flag cut shorter", bash("git commit --no-veri -m x"), BLOCK),
        ("a merge that skips signatures", bash("git merge --no-verify-signatures origin/main"), PASS),
        ("hooks path emptied for one merge", bash("git -c core.hookspath=/dev/null merge x"), BLOCK),
        ("hooks path emptied for good", bash("git config core.hooksPath /dev/null"), BLOCK),
        ("hooks path set to nothing", bash("git config --local core.hooksPath ''"), BLOCK),
        ("hooks path moved to an empty folder", bash("git -C /x config core.hooksPath /tmp/empty"), BLOCK),
        ("hooks path set the new way", bash("git config set core.hooksPath /dev/null"), BLOCK),
        ("hooks path removed", bash("git config --unset core.hooksPath"), BLOCK),
        ("hooks path removed the new way", bash("git config unset core.hooksPath"), BLOCK),
        ("hooks path removed, scope after the verb", bash("git config --unset --global core.hooksPath"), BLOCK),
        ("hooks path removed the new way, with a scope", bash("git config unset --local core.hooksPath"), BLOCK),
        ("hooks path moved to a folder named after having none", bash("git config core.hooksPath /tmp/no-hooks"), BLOCK),
        ("am without its hooks", bash("git am -n x.patch"), BLOCK),
        ("am without its hooks, abbreviated", bash("git am --no-v x.patch"), BLOCK),
        ("am with a signature", bash("git am -3 -s x.patch"), PASS),
        ("husky off inside an if", bash("if HUSKY=0 git push; then echo ok; fi"), BLOCK),
        ("husky off under time", bash("time HUSKY=0 git push"), BLOCK),
        ("husky off under timeout", bash("HUSKY=0 timeout 60 git push"), BLOCK),
        ("husky off with a full path to git", bash("HUSKY=0 /usr/bin/git push"), BLOCK),
        ("hooks path read", bash("git config core.hooksPath"), PASS),
        ("hooks path read with its origin", bash("git config --get core.hooksPath --show-origin"), PASS),
        ("hooks path read the new way", bash("git config get core.hooksPath"), PASS),
        *((f"hooks path installed as {name}", bash(f"git config core.hooksPath {name}"), PASS)
          for name in ("git_hooks", ".git_hooks", "tools/dev-hooks", "commit-hooks", ".husky/_",
                       "$(git rev-parse --show-toplevel)/.githooks")),
        *((f"hooks path moved to {name}", bash(f"git config core.hooksPath {name}"), BLOCK)
          for name in ("/tmp/hooks", "empty-hooks", ".nohooks")),
        ("hooks path installed for everyone", bash("git config --global core.hooksPath ~/.config/git/hooks"), PASS),
        ("a search for the setting", bash("git grep config core.hooksPath src"), PASS),
        ("hooks path read, and then more", bash("git config --get core.hooksPath 2>/dev/null; ls /tmp"), PASS),
        ("hooks path read with a fallback", bash("git config core.hooksPath || echo none"), PASS),
        ("hooks path read into a file", bash("git config core.hooksPath > /tmp/x"), PASS),
        ("hooks path installed", bash("git config core.hooksPath .husky"), PASS),
        ("hooks path installed, in a folder", bash("git config core.hooksPath ./.githooks"), PASS),
        ("husky off for one push", bash("HUSKY=0 git push"), BLOCK),
        ("husky off through env", bash("env HUSKY=0 git commit -m x"), BLOCK),
        ("husky off for the session", bash("export HUSKY=0 && git push"), BLOCK),
        ("lefthook off", bash("LEFTHOOK=false git push"), BLOCK),
        ("husky off for an install", bash("HUSKY=0 npm ci"), PASS),
        ("husky off for an install, then a push", bash("HUSKY=0 npm ci && git push"), PASS),
        ("a search for the switch", bash("git grep HUSKY=0"), PASS),
        ("a message that names the switch", bash('git commit -m "drop HUSKY=0 from ci"'), PASS),
        ("a dry run", bash("git push -n origin x"), PASS),
        ("lease with if-includes", bash("git push --force-if-includes --force-with-lease origin x"), PASS),
        ("a message glued to -m", bash("git commit -mfinal"), PASS),
        ("a branch name with -f inside", bash("git push origin feat/a-fix"), PASS),
        ("a -C path and an ordinary push", bash("git -C /x push -u origin feat/a"), PASS),
        ("the rule itself, in prose", write(os.path.join(tmp, "CLAUDE.md"), "Never run `git push --no-verify`.\n"), PASS),
        ("a line that already had it", edit(src, "run('git push --no-verify')", "run('git push --no-verify') // x"), PASS),
        ("a second skip", edit(test_file, "it.skip('a')", "it.skip('a'); it.skip('b')"), BLOCK),
        ("a skipped chain", edit(test_file, "test.describe(", "test.describe.skip("), BLOCK),
        ("skipIf that is always true", edit(test_file, "it(", "it.skipIf(true)("), BLOCK),
        ("skipIf on a condition", edit(test_file, "it(", "it.skipIf(process.platform === 'win32')("), PASS),
        ("xfail added", edit("/r/tests/test_a.py", "def test_a", "@pytest.mark.xfail\ndef test_a"), BLOCK),
        ("skip in a test folder's README", write(os.path.join(tmp, "tests", "README.md"), "Never use it.only here\n"), PASS),
        ("a skip that is not a test's", edit(test_file, "a", 'items.skip("a")'), PASS),
        *((f"hook skipped inside {name}", bash(f"{shell} 'git push --no-verify'"), BLOCK)
          for name, shell in (("a login shell", "bash -lc"), ("env bash", "env bash -c"),
                              ("sudo sh", "sudo sh -c"), ("a shell with options", "bash -euo pipefail -c"))),
        ("the flag in a message, beside a shell", bash("bash -lc 'npm test'; git commit -m 'never git push --no-verify'"), PASS),
        ("a script's own flag before a string", bash("bash run.sh -config 'git push --no-verify'"), PASS),
        ("a shell option with a value before -c", bash("bash -o pipefail -c 'git push --no-verify'"), BLOCK),
        ("a second push that skips the hook", edit(src, "run('git push --no-verify')",
                                                   "run('git push --no-verify')\nrun('git push --no-verify')"), BLOCK),
        *((f"the short form before {name}", write(os.path.join(tmp, "package.json"), text), BLOCK)
          for name, text in (("a quote", '{"c": "git commit -n"}'), ("a semicolon", '{"c": "git commit -n; ls"}'),
                             ("a parenthesis", '{"c": "(git commit -n)"}'))),
        ("unittest skipIf that is always true", edit("/r/tests/test_a.py", "def test_a", "@unittest.skipIf(True, 'x')\ndef test_a"), BLOCK),
        ("unittest skipUnless that is never true", edit("/r/tests/test_a.py", "def test_a", "@unittest.skipUnless(False, 'x')\ndef test_a"), BLOCK),
        ("unittest skipUnless on a condition", edit("/r/tests/test_a.py", "def test_a", "@unittest.skipUnless(HAS_GIT, 'x')\ndef test_a"), PASS),
        ("threshold removed", edit(cfg, "lines: 90", ""), BLOCK),
        ("threshold in JSON", edit("/r/jest.config.json", '"lines": 90', '"lines": 50'), BLOCK),
        ("fail_under", edit("/r/.coveragerc", "fail_under = 90", "fail_under = 50"), BLOCK),
        ("a decimal threshold", edit(cfg, "lines: 90.5", "lines: 90.1"), BLOCK),
        ("lines in a component", edit("/r/src/coverage-report.tsx", "lines: 90", "lines: 10"), PASS),
    ]
    for name, payload, want in cases:
        check(f"protect-tests: {name}", run("protect-tests.py", payload), want)

# ----------------------------------------------------------------- no-em-dash
print("\n== no-em-dash")
DASH = "\u2014"  # Escaped: this repo's own CI refuses the literal character
hook_src = os.path.join(ROOT, "hooks", "no-em-dash.py")
for name, payload, env, want in [
    ("em dash in a note", write("/tmp/x/nota.md", f"texto {DASH} aqui"), None, BLOCK),
    ("no em dash", write("/tmp/x/nota.md", "texto normal"), None, PASS),
    # No exemption by default: an English technical document is still covered.
    ("docs path not exempt by default", write("/tmp/x/docs/a.md", f"a {DASH} b"), None, BLOCK),
    ("exemption is opt-in and matches", write("/tmp/x/docs/a.md", f"a {DASH} b"), {"NO_EM_DASH_EXEMPT": "/docs/"}, PASS),
    ("exemption is opt-in and misses", write("/tmp/x/docs/a.md", f"a {DASH} b"), {"NO_EM_DASH_EXEMPT": "/never-matches/"}, BLOCK),
    ("a notebook cell", {"tool_name": "NotebookEdit", "tool_input": {
        "notebook_path": "/tmp/x/a.ipynb", "new_source": f"a {DASH} b"}}, None, BLOCK),
    # A hook that flags its own source is a hook nobody can maintain.
    ("its own source", write(hook_src, open(hook_src, encoding="utf8").read()), None, PASS),
]:
    check(f"no-em-dash: {name}", run("no-em-dash.py", payload, env), want)

# --------------------------------------------------------------- pr-body-gate
# Paired hard: this hook stands between the funnel and its own last step, so a
# false positive is a task that cannot finish. Everything uncertain must pass.
print("\n== pr-body-gate")
with tempfile.TemporaryDirectory() as tmp:
    long_body = os.path.join(tmp, "long.md")
    with open(long_body, "w", encoding="utf8") as fh:
        fh.write("## What\n\n" + ("Uma frase inteira que conta algo sobre a mudanca. " * 60) + "\n")
    short_body = os.path.join(tmp, "short.md")
    with open(short_body, "w", encoding="utf8") as fh:
        fh.write("Fecha #1.\n\n## O que muda\n\nO botao passa a dizer Salvar.\n")
    fenced = os.path.join(tmp, "fenced.md")
    with open(fenced, "w", encoding="utf8") as fh:
        fh.write("## Evidence\n\n```\n" + ("x" * 4000) + "\n```\n\nUma linha de prosa.\n")

    for name, cmd, want in [
        ("over budget by file", f"gh pr create --title x --body-file {long_body}", BLOCK),
        ("over budget with =", f"gh pr create --body-file={long_body}", BLOCK),
        ("over budget via -F", f"gh pr create -F {long_body}", BLOCK),
        ("over budget inline", "gh pr create --body '" + ("Uma frase que conta algo. " * 90) + "'", BLOCK),
        ("pr edit is guarded too", f"gh pr edit 7 --body-file {long_body}", BLOCK),
        # Must not block. Each of these is a shape the gate cannot judge, or a
        # body that fits, and blocking any of them strands the funnel.
        ("body that fits", f"gh pr create --body-file {short_body}", PASS),
        ("a fenced block is evidence, not prose", f"gh pr create --body-file {fenced}", PASS),
        ("no body at all", "gh pr create --fill", PASS),
        ("body file not written yet", "gh pr create --body-file /nonexistent/body.md", PASS),
        ("not a pull request command", "npm test", PASS),
        ("gh used for something else", "gh issue list --limit 5", PASS),
        ("unparseable quoting fails open", 'gh pr create --body-file "unclosed', PASS),
        ("budget raised by env", f"gh pr create --body-file {long_body}", PASS),
    ]:
        env = {"KIT_PR_BODY_MAX": "99999", "KIT_PR_BODY_SECTION_MAX": "99999"} if name == "budget raised by env" else None
        check(f"pr-body-gate: {name}", run("pr-body-gate.py", bash(cmd), env), want)

# The same prose, out through the other doors. A body PATCHed through `gh api` is a
# body; a comment, on a pull request or on Jira, gets the tighter comment budget; and
# a repo that turned the ledger off refuses a top-level comment unless it is a reply.
print("\n== pr-body-gate, the other doors")
with tempfile.TemporaryDirectory() as tmp:
    long_body = os.path.join(tmp, "long.md")
    with open(long_body, "w", encoding="utf8") as fh:
        fh.write("## What\n\n" + ("Uma frase inteira que conta algo sobre a mudanca. " * 60) + "\n")
    mid = "Uma frase inteira que conta algo. " * 40
    small = "Uma frase inteira que conta algo. " * 14
    short = "PR #12 is up for review."
    as_json = os.path.join(tmp, "body.json")
    with open(as_json, "w", encoding="utf8") as fh:
        json.dump({"body": open(long_body, encoding="utf8").read()}, fh)
    lite = os.path.join(tmp, "lite")
    os.makedirs(os.path.join(lite, ".claude"))
    with open(os.path.join(lite, ".claude", "funnel.config.json"), "w") as fh:
        json.dump({"ledger": False, "prBody": {"max": 300, "commentMax": 2000}}, fh)
    plain = os.path.join(tmp, "plain")
    os.makedirs(plain)

    def at(cmd, cwd=plain):
        return {**bash(cmd), "cwd": cwd}

    def jira(text, cwd=plain):
        return {"tool_name": "mcp__atlassian__addCommentToJiraIssue", "cwd": cwd,
                "tool_input": {"issueIdOrKey": "ABC-1", "commentBody": text}}

    for name, size in (("slack.md", 640), ("past.md", 700)):
        with open(os.path.join(plain, name), "w") as fh:
            fh.write("## Why\n\n" + ("word " * 200)[:size] + "\n")

    for name, payload, want in [
        ("a body PATCHed from a file", at(f"gh api repos/o/r/pulls/5 -X PATCH -F body=@{long_body}"), BLOCK),
        ("a body PATCHed from JSON", at(f"gh api repos/o/r/pulls/5 --method PATCH --input {as_json}"), BLOCK),
        ("a short body PATCHed inline", at(f"gh api repos/o/r/pulls/5 -X PATCH -f body='{short}'"), PASS),
        ("a PATCH from stdin cannot be read, so it passes", at("jq -n '{}' | gh api repos/o/r/pulls/5 -X PATCH --input -"), PASS),
        ("a GET of the pull request is not a write", at("gh api repos/o/r/pulls/5 --jq .body"), PASS),
        ("a PATCH of the title only", at("gh api repos/o/r/pulls/5 -X PATCH -f title=x"), PASS),
        ("a long pull request comment", at(f"gh pr comment 5 --body '{mid}'"), BLOCK),
        ("a short pull request comment", at(f"gh pr comment 5 --body '{short}'"), PASS),
        ("a long comment POSTed through the API", at(f"gh api repos/o/r/issues/5/comments -f body='{mid}'"), BLOCK),
        ("a long Jira comment", jira(mid), BLOCK),
        ("a one-line Jira comment", jira(short), PASS),
        ("a repo with ledger false refuses a top-level comment", at(f"gh pr comment 5 --body '{short}'", lite), BLOCK),
        ("and the same through the API", at(f"gh api repos/o/r/issues/5/comments -f body='{short}'", lite), BLOCK),
        ("unless it answers a person", at(f"KIT_REPLY=1 gh pr comment 5 --body '{short}'", lite), PASS),
        ("a reply inside a review thread is not top level", at(f"gh api repos/o/r/pulls/comments/9/replies -f body='{short}'", lite), PASS),
        ("a repo with ledger false still takes a Jira comment", jira(short, lite), PASS),
        ("the repo config's commentMax raises the comment budget", jira(mid, lite), PASS),
        ("the repo config's max lowers the body budget", at(f"gh pr create --body '{small}'", lite), BLOCK),
        ("that body fits the default", at(f"gh pr create --body '{small}'"), PASS),
        ("a section inside the slack kit pr-body gives", at("gh pr create --body-file slack.md"), PASS),
        ("a section past the slack", at("gh pr create --body-file past.md"), BLOCK),
        ("a long review", at(f"gh pr review 5 --comment --body '{mid}'"), BLOCK),
        ("a long issue comment", at(f"gh issue comment 5 --body '{mid}'"), BLOCK),
        ("an issue comment where the ledger is off", at(f"gh issue comment 5 --body '{short}'", lite), PASS),
        ("a search for the command", at('grep -rn "gh pr comment" docs', lite), PASS),
        ("a commit message naming it", at('git commit -m "docs: gh pr comment is refused"', lite), PASS),
    ]:
        check(f"pr-body-gate: {name}", run("pr-body-gate.py", payload), want)

# ------------------------------------------------------- non-object payloads
# A text the hook cannot see passes, and says that nothing measured it. A variable the same
# command assigns, and a file read with cat, are not such a text.
print("\n== pr-body-gate, a text behind the shell")
with tempfile.TemporaryDirectory() as tmp:
    prose = "Uma frase inteira que conta algo sobre a mudanca. " * 60
    with open(os.path.join(tmp, "long.md"), "w", encoding="utf8") as fh:
        fh.write(prose)
    with open(os.path.join(tmp, "short.md"), "w", encoding="utf8") as fh:
        fh.write("O botao passa a dizer Salvar.")

    def told(cmd):
        done = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "guards.py")], capture_output=True, text=True,
                              input=json.dumps({**bash(cmd), "hook_event_name": "PreToolUse", "cwd": tmp}))
        return done.returncode, "was not checked" in done.stdout

    for name, cmd, want in [
        ("a variable of the same command", f"BODY='{prose}'; gh pr create --body \"$BODY\"", (BLOCK, False)),
        ("a file behind a variable", 'F=long.md; gh pr create --body-file "$F"', (BLOCK, False)),
        ("a file read with cat", 'gh pr create --body "$(cat long.md)"', (BLOCK, False)),
        ("a heredoc", f"gh pr create --body \"$(cat <<'EOF'\n{prose}\nEOF\n)\"", (BLOCK, False)),
        ("a variable through the API", f"B='{prose}'; gh api repos/o/r/pulls/5 -X PATCH -f body=\"$B\"", (BLOCK, False)),
        ("a short file read with cat", 'gh pr create --body "$(cat short.md)"', (PASS, False)),
        ("a variable from somewhere else", 'gh pr create --body "$BODY"', (PASS, True)),
        ("a variable that names itself", 'A="$A"; gh pr create --body "$A"', (PASS, True)),
        ("the output of a program", 'gh pr create --body "$(./describe.sh)"', (PASS, True)),
        ("a file this command writes", "echo x > new.md && gh pr create --body-file new.md", (PASS, True)),
        ("an API body from stdin", "jq -n '{}' | gh api repos/o/r/pulls/5 -X PATCH --input -", (PASS, True)),
        ("a comment from a variable", 'gh pr comment 5 --body "$NOTE"', (PASS, True)),
        ("no body at all", "gh pr create --fill", (PASS, False)),
        ("a title only", "gh api repos/o/r/pulls/5 -X PATCH -f title=x", (PASS, False)),
        ("a text that mentions a variable", "gh pr create --body 'Reads $HOME now.'", (PASS, False)),
    ]:
        check(f"pr-body-gate: {name}", told(cmd), want)

# Valid JSON that is not an object is still not an event. Every hook that reads
# stdin, whether hooks.json or kit-hook.sh runs it, must treat it like unparseable
# stdin: exit 0 and say nothing, never a traceback.
hooks_dir = os.path.join(ROOT, "hooks")
registered = sorted(
    name for name in os.listdir(hooks_dir)
    if name.endswith(".py") and "sys.stdin" in open(os.path.join(hooks_dir, name)).read()
)
quiet_env = {k: v for k, v in os.environ.items() if not k.startswith("KIT_")}
sandbox = tempfile.mkdtemp()
quiet_env.update({
    "KIT_FRESHNESS_INTERVAL": "0",
    "KIT_FRESHNESS_UPDATE_CMD": "true",
    "KIT_FRESHNESS_BIN_DIR": sandbox,
    "CLAUDE_CONFIG_DIR": sandbox,
})
for hook in registered:
    for raw in ("null", "[]", '"text"', "1"):
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "hooks", hook)],
            input=raw, capture_output=True, text=True, env=quiet_env,
        )
        got = proc.returncode if not proc.stderr else f"{proc.returncode}+stderr"
        check(f"{hook}: a {raw} payload fails open silently", got, PASS)

print()
if failures:
    print(f"{len(failures)} falha(s): {', '.join(failures)}")
    sys.exit(1)
print(f"all passed ({len(checked)} cases)")
