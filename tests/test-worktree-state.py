#!/usr/bin/env python3
"""Proves what `worktree` will and will not delete.

    python3 tests/test-worktree-state.py

Every case here is a state a real worktree was found in. Two of them are the
reason this file exists:

- An **open** pull request at exactly the local head used to mean KEEP, which made
  the funnel's own teardown step impossible: stage 5 opens the pull request and
  then asks for the worktree back. Every task leaked one, 27 worktrees and 35 GB
  on the machine where it was measured.
- A worktree sitting **exactly** on the base tip with nothing of its own is what a
  worktree created seconds ago looks like. `gc` runs at ship now, so calling that
  FINISHED would delete the worktree another session is still setting up. A head
  that is merely an *ancestor* of the base is a different thing and stays
  removable.

`gh` is stubbed, because the states worth testing are the tracker's answers and a
real one would need a real pull request.
"""
import os
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKTREE = os.path.join(KIT, "scripts", "worktree")
PASS, FAIL = 0, 0


def check(name, got, want, compare=lambda a, b: a == b):
    global PASS, FAIL
    if compare(got, want):
        PASS += 1
        print("ok    %s" % name)
    else:
        FAIL += 1
        print("FAIL  %s\n        got  %r\n        want %r" % (name, got, want))


def contains(got, want):
    return want in got


def git(root, *args, **kw):
    return subprocess.run(["git"] + list(args), cwd=root, check=kw.get("check", True),
                          capture_output=True, text=True).stdout


def fake_gh(bindir, table):
    """A `gh` that answers `pr list --head <branch>` from a table, and nothing else.

    The real command is asked for state, number and headRefOid as one string, so
    that is exactly what this prints.
    """
    os.makedirs(bindir, exist_ok=True)
    path = os.path.join(bindir, "gh")
    lines = ["#!/bin/sh", 'head=""', 'for a in "$@"; do',
             '  [ "$prev" = "--head" ] && head="$a"; prev="$a"', 'done', "case \"$head\" in"]
    for branch, answer in table.items():
        lines.append('  %s) printf \'%s\\n\' ;;' % (branch, answer))
    lines += ["  *) : ;;", "esac", "exit 0"]
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(path, 0o755)
    return path


def build(root):
    """A repository with a real origin, so ancestry questions have real answers."""
    remote = os.path.join(root, "remote.git")
    work = os.path.join(root, "work")
    git(root, "init", "-q", "--bare", "-b", "main", remote)
    git(root, "clone", "-q", remote, work)
    git(work, "config", "user.email", "t@t")
    git(work, "config", "user.name", "t")
    os.makedirs(os.path.join(work, ".claude"), exist_ok=True)
    with open(os.path.join(work, ".claude/funnel.config.json"), "w") as fh:
        fh.write('{"base": "main", "branch": {"pattern": "{prefix}/{issue}-{slug}", "prefix": {"feature": "feat", "bug": "fix"}}, '
                 '"worktree": {"path": "../wt-{issue}", "setup": ["test ! -e ../fail-setup"]}, "gates": {}, "stages": {}}')
    with open(os.path.join(work, "a.txt"), "w") as fh:
        fh.write("one\n")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "base one")
    old_main = git(work, "rev-parse", "HEAD").strip()
    with open(os.path.join(work, "a.txt"), "w") as fh:
        fh.write("two\n")
    git(work, "commit", "-qam", "base two")
    git(work, "push", "-q", "origin", "main")
    return work, old_main


def add_worktree(work, root, name, start):
    path = os.path.join(root, name)
    git(work, "worktree", "add", "-q", "-b", name, path, start)
    return path


def commit_in(path, text):
    with open(os.path.join(path, "b.txt"), "w") as fh:
        fh.write(text)
    git(path, "add", "-A")
    git(path, "commit", "-qm", "work " + text)
    return git(path, "rev-parse", "HEAD").strip()


def run(work, env, *args):
    e = dict(os.environ)
    e["FUNNEL_FAST"] = "1"
    e.update(env)
    out = subprocess.run([WORKTREE] + list(args), cwd=work, capture_output=True, text=True, env=e)
    return out.stdout + out.stderr, out.returncode


def state_line(output, name):
    for line in output.splitlines():
        if (" " + name + " ") in (" " + line.replace("\t", " ") + " ") or line.split()[1:2] == [name]:
            return line
    for line in output.splitlines():
        if name in line:
            return line
    return ""


def spaces_and_deleted_folders():
    root = os.path.realpath(tempfile.mkdtemp(prefix="kit-wt space-"))
    try:
        work, old_main = build(root)
        bindir = os.path.join(root, "scripts")
        fake_gh(bindir, {})
        env = {"PATH": bindir + os.pathsep + os.environ["PATH"]}

        out, rc = run(work, env, "add", "5", "first")
        check("add puts the worktree beside a repository with a space in its path",
              (rc, os.path.isdir(os.path.join(root, "wt-5"))), (0, True))
        out, rc = run(work, env, "rm", "5", "--dry-run", "--force")
        check("rm finds it by its issue", (rc, "would remove " + os.path.join(root, "wt-5") in out), (0, True))

        gone = add_worktree(work, root, "feat/30-gone", old_main)
        loose = os.path.join(root, "loose")
        git(work, "worktree", "add", "-q", "--detach", loose, "origin/main")
        landed = add_worktree(work, root, "landed", old_main)
        commit_in(landed, "landed\n")
        git(landed, "reset", "-q", "--hard", old_main)
        shutil.rmtree(gone)
        shutil.rmtree(loose)

        def registered(path):
            return "worktree " + path + "\n" in git(work, "worktree", "list", "--porcelain")

        for fast in ("1", "0"):
            out, rc = run(work, dict(env, FUNNEL_FAST=fast), "list")
            check("list shows a deleted folder and the ones after it, FUNNEL_FAST=" + fast,
                  (rc, "GONE" in state_line(out, "30-gone"), "FINISHED" in state_line(out, "landed")), (0, True, True))
        out, rc = run(work, env, "gc")
        check("gc without --yes keeps the record of a deleted folder", (rc, registered(gone)), (0, True))
        out, rc = run(work, env, "rm", "30", "--dry-run")
        check("rm takes a deleted folder by its issue", (rc, "would remove" in out), (0, True))
        out, rc = run(work, env, "gc", "--yes")
        check("gc --yes drops the record and goes on",
              (rc, registered(gone), os.path.isdir(landed), "2 of 4 removed" in out), (0, False, False, True))
        check("and keeps the branch", "feat/30-gone" in git(work, "branch"), True)
        check("a deleted detached worktree is kept, its commits have no other name", registered(loose), True)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    spaces_and_deleted_folders()
    root = tempfile.mkdtemp(prefix="kit-wtstate-")
    try:
        work, old_main = build(root)
        bindir = os.path.join(root, "scripts")

        # fresh: created at the base tip, nothing of its own. Must survive gc.
        fresh = add_worktree(work, root, "fresh", "origin/main")
        # behind: just created too, and then somebody else merged.
        behind = add_worktree(work, root, "behind", old_main)
        # landed: had a commit of its own, and the base has it now.
        landed = add_worktree(work, root, "landed", old_main)
        commit_in(landed, "landed\n")
        git(landed, "reset", "-q", "--hard", old_main)
        # followed: no commit of its own, brought up to date once, and then the base moved on.
        followed = add_worktree(work, root, "followed", old_main)
        git(followed, "merge", "-q", "--ff-only", "origin/main")
        git(followed, "reset", "-q", "--hard", old_main)
        # merged-ahead: commits made after the merge.
        merged_ahead = add_worktree(work, root, "merged-ahead", "origin/main")
        oid_old_merge = commit_in(merged_ahead, "landed part\n")
        commit_in(merged_ahead, "after the merge\n")
        # orphan: commits and no pull request. loose: a detached head.
        orphan = add_worktree(work, root, "orphan", "origin/main")
        commit_in(orphan, "nowhere else\n")
        loose = os.path.join(root, "loose")
        git(work, "worktree", "add", "-q", "--detach", loose, "origin/main")
        # open-at-head: a pull request showing exactly what is here.
        at_head = add_worktree(work, root, "open-at-head", "origin/main")
        oid_at_head = commit_in(at_head, "pushed\n")
        # open-ahead: local commits the pull request has not seen.
        ahead = add_worktree(work, root, "open-ahead", "origin/main")
        oid_seen = commit_in(ahead, "seen\n")
        commit_in(ahead, "unseen\n")
        # open-unfetched: the pull request head is a commit this repo does not have.
        unfetched = add_worktree(work, root, "open-unfetched", "origin/main")
        commit_in(unfetched, "local only\n")
        # merged-at-head: the case that already worked, kept as a regression.
        merged = add_worktree(work, root, "merged-at-head", "origin/main")
        oid_merged = commit_in(merged, "merged\n")
        # dirty: an edit nobody committed.
        dirty = add_worktree(work, root, "dirty", "origin/main")
        with open(os.path.join(dirty, "c.txt"), "w") as fh:
            fh.write("uncommitted\n")

        fake_gh(bindir, {
            "open-at-head": "OPEN 11 " + oid_at_head,
            "open-ahead": "OPEN 12 " + oid_seen,
            "open-unfetched": "OPEN 13 " + ("d" * 40),
            "merged-at-head": "MERGED 14 " + oid_merged,
            "merged-ahead": "MERGED 15 " + oid_old_merge,
        })
        env = {"PATH": bindir + os.pathsep + os.environ["PATH"]}

        out, rc = run(work, env, "gc", "--dry-run")
        if rc != 0:
            out2, _ = run(work, env, "list")
            out = out + "\n--- list ---\n" + out2
        check("gc lists every worktree", out.count("fresh"), 1, lambda a, b: a >= b)

        check("a worktree at the exact base tip is kept",
              state_line(out, "fresh"), "KEEP nothing of its own yet", contains)
        check("one just created stays when the base moves on",
              state_line(out, "behind"), "KEEP nothing of its own yet", contains)
        check("one that only followed the base is kept",
              state_line(out, "followed"), "KEEP nothing of its own yet", contains)
        check("one that had a commit and is in the base is finished",
              state_line(out, "landed"), "FINISHED head is in main", contains)
        check("commits past a merged pull request are kept",
              state_line(out, "merged-ahead"), "KEEP 1 commit(s) past the head pr #15 merged", contains)
        check("commits with no pull request are kept",
              state_line(out, "orphan"), "KEEP 1 commit(s) not in main, no pr", contains)
        check("a detached head is kept", state_line(out, "loose"), "KEEP detached head", contains)
        refused, rc = run(work, env, "rm", work)
        check("rm refuses the main checkout", (rc != 0, "main checkout" in refused), (True, True))
        check("an open pull request at this exact head is finished",
              state_line(out, "open-at-head"),
              "FINISHED pr #11 open at this exact head", contains)
        check("commits the open pull request has not seen are kept",
              state_line(out, "open-ahead"), "KEEP 1 commit(s) past the head pr #12", contains)
        check("an unfetched open head is kept, and says why",
              state_line(out, "open-unfetched"), "never fetched", contains)
        check("a merged pull request at this exact head is still finished",
              state_line(out, "merged-at-head"),
              "FINISHED pr #14 merged at this exact head", contains)
        check("an uncommitted edit is still kept",
              state_line(out, "dirty"), "KEEP uncommitted changes", contains)

        # The whole point: gc would remove the shipped one and leave the fresh one.
        would = [ln for ln in out.splitlines() if ln.startswith("would rm")]
        kept = [ln for ln in out.splitlines() if ln.startswith("keep")]
        check("gc would remove the shipped worktree",
              any("open-at-head" in ln for ln in would), True)
        check("gc would not remove the fresh one",
              any("fresh" in ln for ln in kept), True)
        check("gc would not remove the dirty one",
              any("dirty" in ln for ln in kept), True)
        check("gc removes nothing without --yes", "nothing removed" in out, True)

        # rm follows the same verdict: no --force needed for a shipped worktree,
        # and still refused for anything with work in it.
        out, rc = run(work, env, "rm", at_head, "--dry-run")
        check("rm accepts the shipped worktree without --force", rc, 0)
        check("rm prints how to recreate it", "recreate with: git worktree add" in out, True)

        out, rc = run(work, env, "rm", fresh)
        check("rm refuses a worktree at the exact base tip", rc != 0, True)
        check("and names the reason", "nothing of its own yet" in out, True)
        check("the refused worktree is still there", os.path.isdir(fresh), True)

        out, rc = run(work, env, "rm", dirty)
        check("rm still refuses uncommitted changes", rc != 0, True)

        # And --yes actually removes, which is the half a dry run cannot prove.
        # Started in one of the worktrees it removes, which is where a task ends.
        out, rc = run(at_head, env, "gc", "--yes")
        check("gc --yes finishes from a worktree it removes", (rc, "3 of " in out), (0, True))
        check("gc --yes removes the shipped worktree", os.path.isdir(at_head), False)
        check("gc --yes removes the other finished ones", (os.path.isdir(landed), os.path.isdir(merged)), (False, False))
        check("gc --yes keeps the fresh one", os.path.isdir(fresh), True)
        check("gc --yes keeps the dirty one", os.path.isdir(dirty), True)
        check("gc --yes keeps the unfetched one", os.path.isdir(unfetched), True)
        check("gc --yes reports what it removed", "removed" in out, True)

        def branches():
            return git(work, "branch", "--format=%(refname:short)").split()

        out, rc = run(work, env, "add", "7", "slow-page")
        check("add creates the worktree", (rc, os.path.isdir(os.path.join(root, "wt-7"))), (0, True))
        check("on the branch the config names", "feat/7-slow-page" in branches(), True)
        check("without tracking the base", git(work, "config", "--get", "branch.feat/7-slow-page.merge", check=False), "")
        out, rc = run(work, env, "add", "8", "typo", "--kind", "fix")
        check("--kind takes the prefix itself", (rc, "fix/8-typo" in branches()), (0, True))
        out, rc = run(work, env, "add", "8", "typo", "--kind", "nope")
        check("an unknown kind is refused", (rc != 0, "no branch prefix" in out), (True, True))
        out, rc = run(work, env, "add", "7", "slow-page")
        check("add onto a path that exists is refused, and the branch stays",
              (rc != 0, "already exists" in out, "feat/7-slow-page" in branches()), (True, True, True))
        git(work, "branch", "feat/70-kept")
        out, rc = run(work, env, "add", "70", "kept")
        check("a failed add keeps a branch that was there before", (rc != 0, "feat/70-kept" in branches()), (True, True))
        out, rc = run(work, env, "add", "512", "docs", "--doc-only")
        check("--doc-only skips the setup", (rc, "setup    skipped" in out), (0, True))
        out, rc = run(work, env, "rm", "12")
        check("an issue number matches whole", (rc != 0, "no worktree matches" in out), (True, True))
        commit_in(os.path.join(root, "wt-7"), "stacked")
        out, rc = run(work, env, "add", "9", "on-top", "--from", "feat/7-slow-page")
        check("--from starts on an unpushed branch", git(work, "rev-parse", "fix/8-typo", "feat/9-on-top").split()[1],
              git(work, "rev-parse", "feat/7-slow-page").strip())
        git(work, "push", "-q", "origin", "feat/7-slow-page")
        commit_in(os.path.join(root, "wt-7"), "not pushed")
        run(work, env, "add", "90", "on-top", "--from", "feat/7-slow-page")
        check("--from keeps commits that were not pushed", git(work, "rev-parse", "feat/90-on-top"),
              git(work, "rev-parse", "feat/7-slow-page"))
        out, rc = run(work, env, "add", "9", "second-slice", "--from", "feat/9-on-top")
        check("a second slice of one issue gets a folder of its own",
              (rc, os.path.isdir(os.path.join(root, "wt-9-second-slice"))), (0, True))
        out, rc = run(work, env, "rm", "9", "--dry-run")
        check("an issue with two worktrees is not guessed at",
              (rc != 0, "wt-9-second-slice" in out, "would remove" in out), (True, True, False))
        out, rc = run(work, env, "add", "91", "from-commit", "--from", old_main[:9])
        check("--from takes a commit", (rc, git(work, "rev-parse", "feat/91-from-commit", check=False).strip()), (0, old_main))
        out, rc = run(work, env, "add", "93", "full-commit", "--from", old_main)
        check("--from takes a full commit the remote can also serve",
              (rc, git(work, "rev-parse", "feat/93-full-commit", check=False).strip()), (0, old_main))
        git(work, "remote", "set-head", "origin", "main")
        run(os.path.join(root, "wt-7"), env, "add", "94", "from-head", "--from", "HEAD")
        check("--from HEAD is the commit in front of the person, not the remote's",
              git(work, "rev-parse", "feat/94-from-head", check=False), git(work, "rev-parse", "feat/7-slow-page"))
        out, rc = run(work, env, "add", "92", "from-remote", "--from", "origin/feat/7-slow-page")
        check("--from takes a remote branch by its full name", (rc, "feat/92-from-remote" in branches()), (0, True))
        out, rc = run(work, env, "add", "10", "x", "--from", "missing")
        check("--from an unknown branch is refused", (rc != 0, "could not fetch" in out), (True, True))
        open(os.path.join(root, "fail-setup"), "w").close()
        out, rc = run(work, env, "add", "11", "broken")
        check("a failed setup leaves no branch to trip the retry", (rc != 0, "feat/11-broken" in branches()), (True, False))
        os.remove(os.path.join(root, "fail-setup"))
        out, rc = run(work, env, "add", "11", "broken")
        check("and the retry works", rc, 0)

        # The card moves with the worktree, so a session cannot forget it.
        board = os.path.join(work, ".claude/board.json")
        log = os.path.join(root, "gh.log")
        with open(os.path.join(bindir, "gh"), "w") as fh:
            fh.write('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\necho ITEM\n' % log)
        with open(board, "w") as fh:
            fh.write('{"provider": "github-projects-v2", "owner": "o", "repo": "r", "projectId": "P", '
                     '"statusFieldId": "F", "columns": {"in_progress": "COLUMN-PROGRESS"}}')
        out, rc = run(work, env, "add", "0", "no-issue")
        check("add with no issue asks the tracker nothing", (rc, os.path.exists(log)), (0, False))
        out, rc = run(work, env, "add", "0", "second-no-issue")
        check("two tasks with no issue do not share a folder",
              (rc, os.path.isdir(os.path.join(root, "wt-0-second-no-issue"))), (0, True))
        out, rc = run(work, env, "add", "12", "carded")
        check("add moves the issue to in progress", (rc, "COLUMN-PROGRESS" in open(log).read()), (0, True))
        check("and assigns it", "api user" in open(log).read(), True)
        with open(board) as fh:
            unassigned = fh.read().replace('{"provider"', '{"assignOnProgress": false, "provider"')
        with open(board, "w") as fh:
            fh.write(unassigned)
        os.remove(log)
        run(work, env, "add", "14", "unowned")
        check("unless the board says not to", "api user" in open(log).read(), False)
        with open(os.path.join(bindir, "gh"), "w") as fh:
            fh.write("#!/bin/sh\nexit 1\n")
        out, rc = run(work, env, "add", "13", "offline")
        check("a tracker that fails keeps the worktree and says how to retry",
              (rc, os.path.isdir(os.path.join(root, "wt-13")), "kit board in_progress --issue 13" in out), (0, True, True))
        git(work, "remote", "set-url", "origin", os.path.join(root, "gone.git"))
        out, rc = run(work, env, "add", "15", "stale")
        check("the base is never taken stale", (rc != 0, "could not fetch" in out), (True, True))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("\n%d passed, %d failed" % (PASS, FAIL))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
