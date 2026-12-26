#!/usr/bin/env python3
"""What `kit unnoticed` lists, what it leaves out, and that it writes nothing in the repository.

    python3 tests/test-unnoticed.py
"""
import glob
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(KIT, "scripts", "unnoticed")
PASS, FAIL = 0, []
PLACE = tempfile.mkdtemp(prefix="place-")
ENV = {**os.environ, "TMPDIR": PLACE}
sys.dont_write_bytecode = True

# Speaks enough of vitest's command line for this suite: run, related, --bail, the JSON report.
VITEST = r"""#!/usr/bin/env node
const fs = require('fs'), path = require('path'), { spawnSync } = require('child_process')
const args = process.argv.slice(2), here = process.cwd()
const out = args.find((a) => a.startsWith('--outputFile=')).slice(13)
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) =>
  e.name === 'node_modules' ? [] : e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)])
let files = walk(here).filter((f) => f.endsWith('.test.js') && !f.includes('.integration.'))
const named = args.slice(1).filter((a) => !a.startsWith('-') && a.includes('.'))
if (args[0] === 'related') files = files.filter((f) => named.some((n) => fs.readFileSync(f, 'utf8').includes(path.basename(n))))
else if (named.length) files = files.filter((f) => named.some((n) => f.endsWith(n)))
fs.appendFileSync(path.join(here, 'node_modules', 'seen.log'), args[0] + '\n')
const testResults = files.map((f) => {
  const ok = args[0] === 'related' || spawnSync('node', [f]).status === 0
  return { name: f, status: ok ? 'passed' : 'failed', assertionResults: [{ status: ok ? 'passed' : 'failed', fullName: 'works' }] }
})
fs.writeFileSync(out, JSON.stringify({ testResults }))
const unhandled = files.some((f) => fs.existsSync(path.join(here, 'unhandled')))
process.exit(unhandled || testResults.some((t) => t.status === 'failed') ? 1 : 0)
"""

# Stands for a virtual environment with pytest in it and this repository installed as editable from lib/.
PYTHON = r"""#!%s
import glob, os, re, subprocess, sys
from xml.sax.saxutils import quoteattr
args, root = sys.argv[1:], os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if args[0] == '-c':
    sys.path.append(os.path.join(root, 'lib'))
    sys.exit(0 if args[1] == 'import pytest' else exec(args[1]))
out = next(a for a in args if a.startswith('--junitxml='))[11:]
files = [a for a in args[2:] if a.endswith('.py')] or glob.glob('test_*.py')
env = {**os.environ, 'PYTHONPATH': os.environ.get('PYTHONPATH', '') + os.pathsep + os.path.join(root, 'lib')}
works = lambda code: subprocess.run([sys.executable, '-c', code], env=env).returncode == 0
cases, bad = [], False
for name in (f[:-3] for f in files):
    if not works(f'import {name}'):
        cases.append(f'<testcase classname="" name="{name}"><error message="collection failure"/></testcase>')
        bad = True
        continue
    for test in re.findall(r'^def (test_\w+)', open(name + '.py').read(), re.M):
        skipped = 'skipped' in test and '<skipped/>'
        said = skipped or ('' if works(f'import {name}; {name}.{test}()') else '<failure/>')
        bad = bad or said == '<failure/>'
        cases.append(f'<testcase classname={quoteattr(name)} name={quoteattr(test)}>{said}</testcase>')
open(out, 'w').write('<testsuites><testsuite>' + ''.join(cases) + '</testsuite></testsuites>')
sys.exit(1 if bad else 0)
""" % sys.executable


def check(name, ok, detail=""):
    global PASS
    if ok:
        PASS += 1
        return
    FAIL.append(f"{name}: {detail}")


def git(root, *args):
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"git {' '.join(args)} left {out.returncode}: {out.stdout}{out.stderr}")


def write(root, files):
    for path, text in files.items():
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as fh:
            fh.write(text)


def repo(base, change, commit=True):
    """A repository on main with `base`, and a branch that adds `change`."""
    root = tempfile.mkdtemp(prefix="unnoticed-test-")
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    write(root, base)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "switch", "-q", "-c", "work")
    write(root, change)
    if commit:
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "change")
    return root


def look(root, *args):
    report = os.path.join(root, ".git", "report.json")
    out = subprocess.run([TOOL, "--json", report, *args], cwd=root, capture_output=True, text=True, env=ENV)
    found = json.load(open(report)) if os.path.exists(report) else {}
    return out.returncode, out.stdout + out.stderr, found


def fingerprint(root):
    seen = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = os.path.join(folder, name)
            seen[path] = (hashlib.sha1(open(path, "rb").read()).hexdigest(), os.stat(path).st_mtime_ns)
    return seen


def leftovers(root):
    return os.listdir(PLACE) + glob.glob(os.path.join(root, ".git/claude-kit/unnoticed-*"))


def tool():
    loader = importlib.machinery.SourceFileLoader("unnoticed_tool", TOOL)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("unnoticed_tool", loader))
    loader.exec_module(module)
    return module


def spots(rows):
    return [(row["path"], row["first"]) for row in rows]


PRICE = "import os\n\n\ndef total(items):\n    return sum(items)\n\n\ndef label(n):\n    return str(n)\n"
PRICE_NEW = (
    "import os\nimport sys\n\n\ndef total(items, off=0):\n    if off > 100:\n        raise ValueError(off)\n"
    "    return sum(items) - off\n\n\ndef label(n):\n    # a comment nobody tests\n    return str(n)\n")
PRICE_TEST = "from price import total\nassert total([2, 3]) == 5\nassert total([2, 3], 1) == 4\n"


def plain_command():
    root = repo({"price.py": PRICE, "test_price.py": "from price import total\nassert total([2, 3]) == 5\n", ".gitignore": ".env\n"},
                {"price.py": PRICE_NEW, "test_price.py": PRICE_TEST, ".env": "SECRET=1\n"})
    before = fingerprint(root)
    code, text, found = look(root, "--test", "test ! -e .env && python3 test_price.py")
    check("the guard no test reaches is listed", spots(found.get("unnoticed", [])) == [("price.py", 6)], text)
    check("the import and the comment are noise", found.get("noise") == 2, text)
    check("it exits 0 with something to say", code == 0, text)
    check("no file of the repository changed", fingerprint(root) == before, "")
    check("the copy is gone", not leftovers(root), leftovers(root))
    check("the piece is shown as a diff", "+    if off > 100:" in text, text)

    code, text, _ = look(root, "--test", "false")
    check("a suite red from the start refuses", code == 3 and "before anything is undone" in text, text)
    for asked in (["--test", "touch owned"], ["--json", "owned"]):
        out = subprocess.run([TOOL, "--here", *asked], cwd=root, capture_output=True, text=True, env=ENV)
        check(f"the form that runs without asking refuses {asked[0]}",
              out.returncode == 3 and "without asking" in out.stderr and not os.path.exists(os.path.join(root, "owned")), out.stderr)
    code, text, _ = look(root, "HEAD")
    check("nothing changed refuses", code == 3 and "no code outside the tests" in text, text)
    code, text, _ = look(root, "no-such-commit", "--test", "true")
    check("an unknown commit refuses", code == 3 and "no-such-commit" in text, text)
    code, text, found = look(root, "--test", "python3 test_price.py", "--pieces", "1")
    check("past the limit it says what was not asked", len(found.get("not_run", [])) == 1 and "past the limit" in text, text)
    shutil.rmtree(root)


def not_committed():
    root = repo({"price.py": PRICE, "test_price.py": PRICE_TEST},
                {"price.py": PRICE_NEW, "fees.py": "def fee(n):\n    if n < 0:\n        return 0\n    return n + 1\n",
                 "test_price.py": PRICE_TEST + "from fees import fee\nassert fee(1) == 2\n"}, commit=False)
    _, text, found = look(root, "--test", "python3 test_price.py")
    check("work not committed is read, new files included", spots(found.get("unnoticed", [])) == [("fees.py", 2), ("price.py", 6)], text)
    shutil.rmtree(root)


def split_block():
    before = "def f(a):\n    x = 1\n    y = 2\n    z = 3\n    w = 4\n    return a\n"
    after = "def f(a):\n    v = [\n    1,\n    2,\n    3,\n    4]\n    return a + v[0] * 0\n"
    wrap_old = "A = 1\nB = 2\nC = 3\nD = 4\n"
    wrap_new = "X = (\nA := 1\n) if True else 0\nB = 2\nC = 3\nD = 4\n"
    root = repo({"a.py": before, "b.py": wrap_old, "t.py": ""}, {"a.py": after, "b.py": wrap_new, "t.py": "from a import f\nassert f(1) == 1\nimport b\nassert b.B == 2\n"})
    _, text, found = look(root, "--test", "python3 t.py")
    check("blocks that only parse together are undone together", ("b.py", 1) in spots(found.get("unnoticed", [])), text)
    shutil.rmtree(root)


def taken_away():
    gone = "def unused():\n    return 2\n\n\nclass Old:\n    pass\n\n\n"
    kept = "A = 1\nB = 2\nC = 3\nLIMIT = 1\n"
    root = repo({"a.py": gone + kept + "LIMIT = 5\n", "t.py": "import a\n"}, {"a.py": kept})
    _, text, found = look(root, "--test", "python3 t.py")
    check("a removed function nothing calls is not listed, and a removed statement is, apart from the rest",
          [(r["kind"], r["diff"]) for r in found.get("unnoticed", [])] == [("gone", ["-LIMIT = 5"])] and found.get("noise") == 0
          and [r["path"] for r in found.get("removed", [])] == ["a.py"] and "a.py:1   -def unused():" in text
          and text.startswith("only code this change removed") and "a.py:5   -LIMIT = 5" in text, text)
    shutil.rmtree(root)


def only_types():
    old = "import typing as t\nT = t.TypeVar('T')\nA = 1\nB = 2\n"
    new = ("import typing as t\nif t.TYPE_CHECKING:\n    T = t.TypeVar('T')\nA = 1\nB = 2\n"
           "class Shape(t.TypedDict):\n    name: str\nC = 3\nD = 4\nif B:\n    A = 9\n")
    root = repo({"a.py": old, "t.py": "import a\n"}, {"a.py": new})
    _, text, found = look(root, "--test", "python3 t.py")
    texts = "\n".join(line for row in found.get("unnoticed", []) for line in row["diff"])
    check("what only a type checker reads is noise, and a real `if` is not", "TYPE_CHECKING" not in texts and "A = 9" in texts, text)
    shutil.rmtree(root)


def node_repo(base, change):
    kit = {"node_modules/.bin/vitest": VITEST, "node_modules/.prisma/client.js": "generated\n", "node_modules/.cache/x": "x\n"}
    root = repo({".gitignore": "node_modules\ndist\n", **base}, change)
    write(root, kit)
    os.chmod(os.path.join(root, "node_modules/.bin/vitest"), 0o755)
    return root


def runner_that_reports():
    cart = "exports.add = (a, b) => a + b\nexports.tax = (n) => n\n"
    cart = cart.replace("\n", "\n\n\n") + "exports.gone = 1\n"
    cart_new = cart.replace("(n) => n", "(n) => n * 2").replace("gone = 1", "gone = 2")
    write_client = "require('fs').writeFileSync(__dirname + '/node_modules/.prisma/client.js', 'changed')\n"
    root = node_repo(
        {"package.json": json.dumps({"devDependencies": {"vitest": "4"}}), "cart.js": cart, "alone.js": "exports.x = 1\n",
         "red.test.js": "process.exit(1)\n",
         "cart.integration.test.js": "require('./cart.js')\n", "alone.integration.test.js": "require('./alone.js')\n",
         "cart.test.js": write_client + "const c = require('./cart.js'); if (c.add(1, 1) !== 2) process.exit(1)\n",
         "far.test.js": "const c = require('./' + 'ca' + 'rt'); if (c.tax(1) !== 2) process.exit(1)\n"},
        {"cart.js": cart_new, "alone.js": "exports.x = 2\n"})
    before = fingerprint(root)
    code, text, found = look(root)
    check("a piece only a far test notices is not listed, and the other one is",
          spots(found.get("unnoticed", [])) == [("cart.js", 7)] and found.get("noticed") == 1, text)
    check("a slow test the run leaves out is named under the piece it may cover",
          [r["left_out"] for r in found.get("unnoticed", [])] == [["cart.integration.test.js"]]
          and "not run here, and it names this file: cart.integration.test.js" in text, text)
    check("a file no test loads is named once", found.get("unloaded") == ["alone.js"], text)
    check("a test already red does not count", "already fail before" in text, text)
    after = fingerprint(root)
    check("a generated client the tests write stays as it was", before == after,
          [p for p in after if before.get(p) != after[p]])
    shutil.rmtree(root)


def packages():
    build = "mkdir -p dist && cp src/index.js dist/index.js"
    base = {
        "package.json": "{}",
        "packages/core/package.json": json.dumps({"name": "@x/core", "main": "./dist/index.js", "scripts": {"build": build}, "devDependencies": {"vitest": "4"}}),
        "packages/core/src/index.js": "exports.one = () => 1\nexports.two = () => 2\n",
        "packages/core/core.test.js": "require('./src/index.js')\n",
        "packages/app/package.json": json.dumps({"name": "@x/app", "dependencies": {"@x/core": "*"}, "devDependencies": {"vitest": "4"}}),
        "packages/app/app.test.js": "if (require('../core/dist/index.js').one() !== 10) process.exit(1)\n"}
    root = node_repo(base, {"packages/core/src/index.js": "exports.one = () => 10\nexports.gap = 0\nexports.gap2 = 0\nexports.two = () => 20\n"})
    write(root, {"packages/core/dist/index.js": open(os.path.join(root, "packages/core/src/index.js")).read(),
                 "packages/core/node_modules/.keep": "", "packages/app/node_modules/.keep": ""})
    before = fingerprint(root)
    _, text, found = look(root)
    check("the package that reads the built copy has its say", not found.get("unnoticed") and found.get("noticed") == 1, text)
    check("the built copy of the repository is not rebuilt", fingerprint(root) == before, "")
    shutil.rmtree(root)


def reports_the_gaps():
    """What the run could not ask about is said, so that silence never reads as "a test covers it"."""
    kit = {"package.json": json.dumps({"devDependencies": {"vitest": "4"}}), "cart.js": "exports.a = 1\n",
           "cart.test.js": "require('fs').existsSync(__dirname + '/cart.js') || process.exit(1)\n",
           "alone.js": "exports.x = 1\n", "alone.integration.test.js": "require('./alone.js')\n"}
    root = node_repo(kit, {"cart.js": "exports.a = 2\n", "alone.js": "exports.x = 2\n", "fresh.js": "exports.one = 1\n"})
    _, text, found = look(root)
    check("a file whose tests stay green with nonsense in it is told apart",
          [(r["path"], r["unread"]) for r in found.get("unnoticed", [])] == [("cart.js", True)] and "none that ran here reads it" in text, text)
    check("a file no test loads names the slow test left out", "alone.js\n    not run here, and it names this file: alone.integration.test.js" in text, text)
    check("a new file with nothing to undo is named", found.get("bare") == ["fresh.js"], text)
    shutil.rmtree(root)

    root = repo({"a.py": "x = 1\ny = 2\nz = 3\nw = 4\n", "t.py": "import a\n"},
                {"a.py": "if True:\n    x = 1\n    y = 2\n    z = 3\n    w = 4\n    v = (5,\n         6)\n"})
    lib = tool()
    pieces = [lib.Piece("a.py", [(6, 1, [])])]
    states = lib.facts(root, [("a.py", lib.undone(open(os.path.join(root, "a.py")).read(), pieces), False)])
    check("a piece that does not parse alone is known as such", not states[0]["parses"], states)
    shutil.rmtree(root)


def python_repo(base, change):
    root = repo({".gitignore": ".venv\n", **base}, change)
    write(root, {".venv/bin/python": PYTHON})
    os.chmod(os.path.join(root, ".venv/bin/python"), 0o755)
    return root


def editable_install():
    old = "def fee(n):\n    return n\n\n\ndef tax(n):\n    return n\n"
    new = "def fee(n):\n    return n + 1\n\n\ndef tax(n):\n    return n + 2\n"
    root = python_repo({"lib/fees.py": old, "test_fees.py": "from fees import fee\n\n\ndef test_fee():\n    assert fee(1) == 1\n"},
                       {"lib/fees.py": new, "test_fees.py": "from fees import fee\n\n\ndef test_fee():\n    assert fee(1) == 2\n\n\n"
                                                            "def test_skipped():\n    assert False\n"})
    before = fingerprint(root)
    _, text, found = look(root)
    check("an editable install does not hide the copy from the tests",
          found.get("noticed") == 1 and [(r["path"], r["first"], r["unread"]) for r in found.get("unnoticed", [])] == [("lib/fees.py", 6, False)], text)
    check("a python run writes nothing in the repository", fingerprint(root) == before, "")
    shutil.rmtree(root)


def collection_error():
    lib, home = tool(), tempfile.mkdtemp(prefix="unnoticed-test-")
    write(home, {"copy/test_a.py": "", "report": '<testsuites><testcase classname="" name="test_a"><error/></testcase>'
                                                '<testcase classname="test_a" name="x"><skipped/></testcase></testsuites>'})
    said = lib.Tests(home, os.path.join(home, "copy"), time.time() + 60).read_report(lib.Runner("pytest", "", ("python3",)), os.path.join(home, "report"))
    check("a file that does not import is a failure of that file, and a skipped test is neither",
          said.files == {"test_a.py"} and len(said.failed) == 1 and not said.passed, said)
    shutil.rmtree(home)


def unhandled_error():
    root = node_repo({"package.json": json.dumps({"devDependencies": {"vitest": "4"}}), "a.js": "exports.a = 1\n",
                      "a.test.js": "const fs = require('fs'); if (require('./a.js').a !== 2) fs.writeFileSync(__dirname + '/unhandled', '')\n"},
                     {"a.js": "exports.a = 2\n"})
    _, text, found = look(root)
    check("an error outside every test counts as noticing", found.get("noticed") == 1 and not found.get("unnoticed"), text)
    shutil.rmtree(root)


def links():
    outside = tempfile.mkdtemp(prefix="unnoticed-test-")
    write(outside, {"data/kept": "mine\n", "deps/node_modules/pkg/index.js": "module.exports = 1\n"})
    base = {".gitignore": "node_modules\ndist\n.env\n", "src/real.txt": "x\n", "a.py": "A = 1\n", "sub/.keep": "",
            "dist/.env": "SECRET=1\n"}
    root = repo(base, {"a.py": "A = 2\n"})
    os.symlink(os.path.join(outside, "data"), os.path.join(root, "data"))
    os.symlink(os.path.join(root, "src"), os.path.join(root, "alias"))
    os.symlink(os.path.join(outside, "deps/node_modules"), os.path.join(root, "node_modules"))
    write(root, {"dist/index.js": "x\n", "dist/.env": "SECRET=1\n",
                 "sub/node_modules/.tmp/state": "x\n", "sub/node_modules/client/schema.prisma": "x\n",
                 "sub/node_modules/client/deep/index.js": "x\n", "sub/node_modules/pkg/index.js": "x\n"})
    lib, home = tool(), tempfile.mkdtemp(prefix="unnoticed-test-")
    copy = os.path.join(home, "copy")
    os.mkdir(copy)
    left = lib.make_copy(root, copy)
    inode = lambda *parts: os.stat(os.path.join(*parts)).st_ino
    check("a link that leaves the repository is left out and named", left == ["data"] and not os.path.lexists(os.path.join(copy, "data")), left)
    check("an absolute link into the repository leads into the copy", os.path.realpath(os.path.join(copy, "alias")) == os.path.realpath(os.path.join(copy, "src")),
          os.path.realpath(os.path.join(copy, "alias")))
    check("packages linked from elsewhere come along", os.path.isfile(os.path.join(copy, "node_modules/pkg/index.js"))
          and not os.path.islink(os.path.join(copy, "node_modules")), "")
    written = ["sub/node_modules/.tmp/state", "sub/node_modules/client/schema.prisma", "sub/node_modules/client/deep/index.js"]
    check("what a script writes inside the packages is a copy of its own", all(inode(root, p) != inode(copy, p) for p in written), written)
    check("the other packages are the same files", inode(root, "sub/node_modules/pkg/index.js") == inode(copy, "sub/node_modules/pkg/index.js"), "")
    check("a secret in a built folder stays behind", os.path.isfile(os.path.join(copy, "dist/index.js")) and not os.path.exists(os.path.join(copy, "dist/.env")), "")
    shutil.rmtree(home)
    shutil.rmtree(root)
    shutil.rmtree(outside)


def surroundings():
    root = repo({"price.py": PRICE, "test_price.py": "import price\n"}, {"price.py": PRICE_NEW, "test_price.py": PRICE_TEST})
    _, text, found = look(root, "--test", 'test "$PWD" = "$(pwd -P)" && test -z "$OLDPWD" && test -f ../.env && test ! -s ../.env && python3 test_price.py')
    check("the tests are told where they are, and find an empty .env above", spots(found.get("unnoticed", [])) == [("price.py", 6)], text)
    write(root, {".claude/funnel.config.json": json.dumps({"base": "main", "gates": {"test": {"cmd": "python3 test_price.py"}}})})
    _, text, found = look(root)
    check("the test command of the config is used with no package.json", spots(found.get("unnoticed", [])) == [("price.py", 6)], text)
    shutil.rmtree(root)


def strays():
    lib, home = tool(), tempfile.mkdtemp(prefix="unnoticed-test-")
    tests = lib.Tests(home, home, time.time() + 60)
    mark = os.path.join(home, "pid")
    tests.spawn(f"setsid sh -c 'echo $$ > {mark}; exec sleep 60' & sleep 60", "", 5)
    pid = int(open(mark).read())
    time.sleep(0.3)
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    check("a process that left the group is stopped too", state in ("", "Z") or state.startswith("Z"), state)
    shutil.rmtree(home)


def python_noise():
    lib = tool()
    same = lambda a, b: lib.python_facts(a, False)["print"] == lib.python_facts(b, False)["print"]
    for name, a, b, noise in (
            ("a sentence", "raise E('no such user here')", "raise E('user was not found')", True),
            ("a log line", "f()\nlogger.info('x %s', a)", "f()", True),
            ("a list called log", "f()\nlog.append(a)", "f()", False),
            ("a separator", "x = ', '", "x = '; '", False),
            ("a pattern", "re.compile('foo bar')", "re.compile('foo baz')", False),
            ("a query", "q = 'select a from b'", "q = 'select a from c'", False),
            ("a field of a data class", "@dataclass\nclass A:\n    x: int", "@dataclass\nclass A:\n    x: int\n    y: int", False),
            ("the type of a model field", "class A(Model):\n    x: int", "class A(Model):\n    x: str", False),
            ("the type of a data class field", "@dataclass\nclass A:\n    x: int", "@dataclass\nclass A:\n    x: str", True),
            ("a plain annotation", "def f(a: int): pass", "def f(a: str): pass", True),
            ("an annotation that runs", "def f(a: Annotated[int, Depends(x)]): pass", "def f(a: Annotated[int, Depends(y)]): pass", False)):
        check(f"python, {name}: {'noise' if noise else 'kept'}", same(a, b) == noise, "")
    check("python, a file of imports is empty", lib.python_facts("import a\n", False)["print"] == "", "")


def js_noise():
    folder = os.environ.get("TYPESCRIPT_FROM") or os.path.dirname(subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip())
    lib = tool()
    if not lib.is_plain_file(os.path.join(folder, "node_modules/typescript/package.json")):
        print("not run: the JavaScript noise cases need typescript, `npm install -g typescript@5`")
        return
    cases = (
        ("a sentence", "throw new Error('no such user')", "throw new Error('user not found')", True),
        ("a log line", "f(); console.log(a)", "f()", True),
        ("a list called log", "f(); log.push(a)", "f()", False),
        ("a separator", "const x = a.join(', ')", "const x = a.join('; ')", False),
        ("a pattern", "new RegExp('foo bar')", "new RegExp('foo baz')", False),
        ("a query", "const q = `select a from b`", "const q = `select a from c`", False),
        ("a type", "const x: string = a", "const x = a as string", True),
        ("a class name", "const x = <a className='p-1' />", "const x = <a className='p-2' />", True),
        ("a title that is computed", "const x = <a title={a} />", "const x = <a title={b} />", False))
    said = lib.facts(folder, [("a.tsx", source, False) for _, a, b, _ in cases for source in (a, b)])
    for i, (name, _, _, noise) in enumerate(cases):
        check(f"javascript, {name}: {'noise' if noise else 'kept'}", (said[2 * i]["print"] == said[2 * i + 1]["print"]) == noise, said[2 * i:2 * i + 2])


def killed():
    root = repo({"price.py": PRICE, "test_price.py": PRICE_TEST}, {"price.py": PRICE_NEW})
    child = subprocess.Popen([TOOL, "--test", "sleep 30"], cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV)
    time.sleep(1.5)
    child.send_signal(signal.SIGTERM)
    child.wait(timeout=10)
    check("stopped half way, it takes its copy with it", not leftovers(root), leftovers(root))
    shutil.rmtree(root)


for case in (plain_command, not_committed, split_block, taken_away, only_types, runner_that_reports, packages, reports_the_gaps,
             editable_install, collection_error, unhandled_error, links, surroundings, strays, python_noise, js_noise, killed):
    case()
shutil.rmtree(PLACE)
print(f"{PASS} passed, {len(FAIL)} failed")
for line in FAIL:
    print(f"FAIL {line}")
sys.exit(1 if FAIL else 0)
