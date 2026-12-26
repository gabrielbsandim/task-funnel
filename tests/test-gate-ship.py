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


# A branch can loosen the checks that judge it. Said once, in the ship output, and never a block.
CI = "jobs:\n  a:\n    steps:\n      - run: npm test\n"
COVERAGE = "export default {\n  lines: 95,\n}\n"
LINT = "export default [{ rules: { 'no-eval': 'error' } }]\n"
FUNNEL = {"base": "main", "gates": {"test": {"cmd": "true"}, "types": {"cmd": "true"}},
          "stages": {"ship": ["test", "types"]}}
CASES = [
    ("a step allowed to fail", {".github/workflows/ci.yml": CI + "        continue-on-error: true\n"}, "continue-on-error"),
    ("a command that always passes", {".github/workflows/ci.yml": CI.replace("npm test", "npm test || true")}, "|| true"),
    ("a lint rule turned off", {"eslint.config.mjs": LINT.replace("'error'", "'off'")}, "no-eval"),
    ("a lower coverage limit", {"vitest.config.ts": COVERAGE.replace("95", "80")}, "lines: 80"),
    ("strict types turned off", {"tsconfig.json": '{"compilerOptions": {\n"strict": false\n}}\n'}, "strict"),
    ("a gate the ship stage lost", {".claude/funnel.config.json": json.dumps({**FUNNEL, "stages": {"ship": ["test"]}})}, "no longer runs types"),
    ("a higher coverage limit", {"vitest.config.ts": COVERAGE.replace("95", "97")}, None),
    ("a new CI step", {".github/workflows/ci.yml": CI + "      - run: npm run lint\n"}, None),
    ("a comment about it", {".github/workflows/ci.yml": CI + "      # never continue-on-error: true\n"}, None),
    ("a line that only moved", {"moved.txt": "x\n", "eslint.config.mjs": LINT.replace("}]", "}]\n// end")}, None),
    ("the same words in the app", {"src/form.ts": "const strict = { strict: false, mode: 'off' }\n"}, None),
    ("a new gate", {".claude/funnel.config.json": json.dumps({**FUNNEL, "gates": {**FUNNEL["gates"], "lint": {"cmd": "true"}},
                                                              "stages": {"ship": ["test", "types", "lint"]}})}, None),
]
with tempfile.TemporaryDirectory() as root:
    git(root, "init", "-q", "-b", "main")
    for folder in (".claude", ".github/workflows", "src"):
        os.makedirs(os.path.join(root, folder))
    for name, text in ((".claude/funnel.config.json", json.dumps(FUNNEL)), (".github/workflows/ci.yml", CI),
                       ("vitest.config.ts", COVERAGE), ("eslint.config.mjs", LINT)):
        write(root, name, text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    for number, (name, files, said) in enumerate(CASES):
        git(root, "checkout", "-q", "-b", "case%d" % number, "main")
        for path, text in files.items():
            write(root, path, text)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", name)
        code, out = gate(root, "ship")
        warned = [line for line in out.splitlines() if line.startswith("looser check")]
        good = len(warned) == 1 and said in warned[0] if said else not warned
        check("%s %s" % (name, "is named, and ships" if said else "is not"), code == 0 and good, (code, out))

# What a push publishes is the commits, so a secret in one of them stops the ship gate even
# when a later commit took it out.
FAKE_GITLEAKS = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as fh:
    fh.write(" ".join(args) + "\\n")
mode = os.environ.get("FAKE_LEAKS", "none")
if mode == "broken":
    sys.exit("unknown flag")
found = [] if mode == "none" else [{"RuleID": rule, "File": os.environ.get("FAKE_FILE", "src/pay.ts"), "StartLine": 7 + i,
                                    "Commit": "abcdef1234567890", "Match": "sk_live_PLAINTEXT",
                                    "Fingerprint": "abcdef1234567890:%s:%d" % (rule, 7 + i)}
                                   for i, rule in enumerate(mode.split(","))]
with open(args[args.index("--report-path") + 1], "w") as fh:
    json.dump(found, fh)
sys.exit(int(args[args.index("--exit-code") + 1]) if found else 0)
"""

# Answers `images`, `run`, `exec` and `rm`, and applies migrations by looking for a marker.
FAKE_DOCKER = """#!/usr/bin/env python3
import io, os, re, sys, tarfile
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as fh:
    fh.write("docker " + " ".join(args)[:200] + "\\n")
if args[0] == "images":
    print(os.environ.get("FAKE_IMAGES", "postgres:9.6\\npostgres:16-alpine\\npostgres:<none>"))
elif args[0] == "run" and os.environ.get("FAKE_RUN") == "down":
    sys.exit("Cannot connect to the Docker daemon")
elif args[0] == "exec" and "-i" in args:
    with tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read())) as tar:
        for name in sorted(tar.getnames()):
            broken = re.search(r"BREAKS (.*)", tar.extractfile(name).read().decode())
            if broken:
                print("FAILED " + name)
                sys.exit("ERROR:  " + broken.group(1))
"""


def tool(folder, name, body):
    path = os.path.join(folder, name)
    with open(path, "w") as fh:
        fh.write(body)
    os.chmod(path, 0o755)


def ship(root, bins, **env):
    log = os.path.join(bins, "log")
    open(log, "w").close()
    done = subprocess.run(["bash", GATE, "ship"], cwd=root, capture_output=True, text=True,
                          env=dict(os.environ, PATH=bins + os.pathsep + os.environ["PATH"], FAKE_LOG=log, **env))
    with open(log) as fh:
        return done.returncode, done.stdout + done.stderr, fh.read()


def repo(root):
    git(root, "init", "-q", "-b", "main")
    os.makedirs(os.path.join(root, ".claude"))
    write(root, ".claude/funnel.config.json", json.dumps({
        "base": "main", "gates": {"test": {"cmd": "true"}}, "stages": {"ship": ["test"]}}))


def migration(root, name, sql):
    folder = os.path.join(root, "db", "migrations", name)
    os.makedirs(folder, exist_ok=True)
    write(folder, "migration.sql", sql)


with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as bins:
    repo(root)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "checkout", "-q", "-b", "feat/x")
    write(root, "a.ts", "1\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "one")
    tool(bins, "gitleaks", FAKE_GITLEAKS)
    tool(bins, "docker", FAKE_DOCKER)

    code, out, log = ship(root, bins)
    fork = subprocess.run(["git", "-C", root, "rev-parse", "main"], capture_output=True, text=True).stdout.strip()
    check("a clean branch ships", code == 0 and "secret" not in out, (code, out))
    check("the scan reads the branch's own commits, redacted", fork + "..HEAD" in log and "--redact" in log, log)
    check("with no merge in it there is one scan", "remerge" not in log, log)
    check("a branch with no migration starts no database", "docker" not in log, log)
    code, out, log = ship(root, bins, FAKE_LEAKS="stripe-access-token")
    check("a provider's key stops the ship gate", code == 1 and "stripe-access-token in src/pay.ts:7" in out
          and "abcdef12" in out, (code, out))
    check("and the value is never printed", "PLAINTEXT" not in out, out)
    code, out, log = ship(root, bins, FAKE_LEAKS="generic-api-key")
    check("a word that only looks like a key is named, and ships",
          code == 0 and "generic-api-key in src/pay.ts:7" in out and "PLAINTEXT" not in out, (code, out))
    code, out, log = ship(root, bins, FAKE_LEAKS=",".join(["generic-api-key"] * 12 + ["github-pat"]))
    check("the key that stops it is named among many that only look like one, with its fingerprint",
          code == 1 and "github-pat in" in out and "abcdef1234567890:github-pat:19" in out and "2 more" in out, (code, out))
    config = open(os.path.join(root, ".claude", "funnel.config.json")).read()
    write(root, ".claude/funnel.config.json", config.replace('"main"', '"nope"'))
    git(root, "commit", "-qam", "base")
    code, out, log = ship(root, bins)
    check("a base that is not here is said by both checks, and ships",
          code == 0 and out.count("shares no commit with nope") == 2, (code, out))
    git(root, "reset", "-q", "--hard", "HEAD~1")
    git(root, "checkout", "-q", "-b", "feat/merge")
    git(root, "commit", "-q", "--allow-empty", "-m", "mine")
    git(root, "merge", "-q", "--no-ff", "-m", "merge", "feat/x")
    git(root, "checkout", "-q", "-b", "other", "feat/x")
    git(root, "commit", "-q", "--allow-empty", "-m", "theirs")
    git(root, "checkout", "-q", "feat/merge")
    git(root, "merge", "-q", "--no-ff", "-m", "merge", "other")
    code, out, log = ship(root, bins)
    check("what a merge commit holds is scanned too", "--merges --remerge-diff --no-prefix " + fork + "..HEAD" in log, log)
    git(root, "checkout", "-q", "feat/x")
    git(root, "checkout", "-q", "-b", "feat/latin")
    with open(os.path.join(os.fsencode(root), b"caf\xe9.txt"), "w") as fh:
        fh.write("x\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "latin")
    code, out, log = ship(root, bins)
    check("a file name that is not UTF-8 ships", code == 0 and "Traceback" not in out, (code, out))
    git(root, "checkout", "-q", "feat/x")
    for rule, path, want in (("curl-auth-header", "README.md", 0), ("gcp-api-key", "app/google-services.json", 0),
                             ("gcp-api-key", "src/maps.ts", 1), ("private-key", "google-services.json", 1)):
        code, out, log = ship(root, bins, FAKE_LEAKS=rule, FAKE_FILE=path)
        check("%s in %s %s" % (rule, path, "stops" if want else "is named, and ships"),
              code == want and "%s in %s:7" % (rule, path) in out, (code, out))
    code, out, log = ship(root, bins, FAKE_LEAKS="broken")
    check("a scan that did not run says so, and ships", code == 0 and "secret scan" in out and "did not run" in out,
          (code, out))
    os.remove(os.path.join(bins, "gitleaks"))
    bare = os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep) if not os.path.exists(os.path.join(d, "gitleaks")))
    done = subprocess.run(["bash", GATE, "ship"], cwd=root, capture_output=True, text=True, env=dict(os.environ, PATH=bare))
    check("a machine without the scanner is told, and ships",
          done.returncode == 0 and "gitleaks is not installed" in done.stdout + done.stderr, done.stderr)

with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as bins:
    repo(root)
    os.makedirs(os.path.join(root, "db", "migrations"))
    write(root, "db/migrations/migration_lock.toml", 'provider = "postgresql"\n')
    migration(root, "001_init", "CREATE TABLE a (id int);\n")
    migration(root, "002_old", "SELECT 1;\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    tool(bins, "gitleaks", FAKE_GITLEAKS)
    tool(bins, "docker", FAKE_DOCKER)

    def branch(name):
        git(root, "checkout", "-q", "main")
        git(root, "checkout", "-q", "-b", name)

    def commit():
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "change")

    branch("good")
    migration(root, "003_new", "ALTER TABLE a ADD b int;\n")
    commit()
    code, out, log = ship(root, bins)
    check("a migration that applies ships", code == 0 and "3 applied to an empty postgres:16-alpine" in out, (code, out))
    check("on a database with no network, removed after", "--network none" in log and "docker rm -f -v" in log, log)
    check("its data is in memory, at a path no version of the image reserves", "--tmpfs /pg -e PGDATA=/pg" in log, log)
    code, out, log = ship(root, bins, FAKE_IMAGES="postgres:17\npgvector/pgvector:pg16")
    check("the image that carries more extensions is preferred", "pgvector/pgvector:pg16" in out, out)
    code, out, log = ship(root, bins, FAKE_IMAGES="redis:7")
    check("no database image is said, and ships", code == 0 and "not applied anywhere" in out, (code, out))
    code, out, log = ship(root, bins, FAKE_RUN="down")
    check("a database that does not start is said, and ships", code == 0 and "not applied anywhere" in out, (code, out))

    branch("bad")
    migration(root, "003_new", "-- BREAKS syntax error at or near \"Loaded\"\n")
    commit()
    code, out, log = ship(root, bins)
    check("a migration that breaks stops the ship gate",
          code == 1 and "003_new" in out and 'syntax error at or near "Loaded"' in out, (code, out))

    branch("setup")
    migration(root, "003_new", "-- BREAKS extension \"postgis\" is not available\n")
    commit()
    code, out, log = ship(root, bins)
    check("an extension the image lacks is not the migration's fault", code == 0 and "postgis" in out, (code, out))

    branch("database")
    migration(root, "003_new", "-- BREAKS database \"app\" does not exist\n")
    commit()
    code, out, log = ship(root, bins)
    check("nor is a database with another name", code == 0 and "not judged" in out, (code, out))

    branch("names")
    for name in ("003_it's", '004_a"b', "005_a\\b"):
        migration(root, name, "SELECT 1;\n")
    commit()
    code, out, log = ship(root, bins)
    check("a folder name with a quote or a backslash is applied like any other", code == 0 and "5 applied" in out, (code, out))
    migration(root, '004_a"b', "-- BREAKS here\n")
    commit()
    code, out, log = ship(root, bins)
    check("and is named when it fails", code == 1 and '004_a"b does NOT APPLY' in out, (code, out))

    branch("no-lock")
    os.remove(os.path.join(root, "db/migrations/migration_lock.toml"))
    migration(root, "003_new", "-- BREAKS sqlite\n")
    commit()
    code, out, log = ship(root, bins)
    check("a folder that names no database is not tried", code == 0 and "docker run" not in log and "was not judged" in out,
          (code, out, log))

    branch("edited")
    migration(root, "002_old", "SELECT 2;\n")
    commit()
    code, out, log = ship(root, bins)
    check("an edited migration is named, and ships", code == 0 and "002_old was already on main" in out, (code, out))

    branch("deleted")
    os.remove(os.path.join(root, "db/migrations/002_old/migration.sql"))
    commit()
    code, out, log = ship(root, bins)
    check("so is a deleted one", code == 0 and "002_old was already on main" in out, (code, out))

    git(root, "checkout", "-q", "main")
    migration(root, "002_old", "-- BREAKS old\n")
    commit()
    branch("inherited")
    migration(root, "003_new", "SELECT 3;\n")
    commit()
    code, out, log = ship(root, bins)
    check("a break the branch inherited is named, and ships", code == 0 and "002_old" in out and "not in this branch" in out,
          (code, out))

    branch("mysql")
    write(root, "db/migrations/migration_lock.toml", 'provider = "mysql"\n')
    migration(root, "003_new", "SELECT 3;\n")
    commit()
    code, out, log = ship(root, bins)
    check("another database is not tried on Postgres, and is said",
          code == 0 and "docker run" not in log and "was not judged" in out, (code, out, log))


sys.exit(failures > 0)
