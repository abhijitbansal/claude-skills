"""core-workflow's delete_merged_branches.py: deletes only what GitHub proves merged."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "plugins/core-workflow/scripts/delete_merged_branches.py"


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    """A clone with a pushed branch `done`, squash-merged as PR 7, and a fake gh."""
    origin, work, bindir = tmp_path / "origin.git", tmp_path / "work", tmp_path / "bin"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(work))
    git(work, "checkout", "-q", "-B", "main")
    git(work, "commit", "-q", "--allow-empty", "-m", "base")
    git(work, "push", "-q", "-u", "origin", "main")
    git(work, "checkout", "-q", "-b", "done")
    git(work, "commit", "-q", "--allow-empty", "-m", "work")
    git(work, "push", "-q", "-u", "origin", "done")
    tip = git(work, "rev-parse", "done")
    git(work, "checkout", "-q", "main")
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(
        f"#!{sys.executable}\nimport os, sys\n"
        "a = ' '.join(sys.argv[1:])\n"
        "print(os.environ['GH_REPO_JSON'] if a.startswith('repo view') else\n"
        "      os.environ['GH_OPEN'] if '--state open' in a else os.environ['GH_MERGED'])\n")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}",
           "GH_REPO_JSON": json.dumps({"defaultBranchRef": {"name": "main"}}),
           "GH_OPEN": "[]",
           "GH_MERGED": json.dumps([{"number": 7, "headRefName": "done", "headRefOid": tip,
                                     "baseRefName": "main"}])}
    return work, env


def run(repo, *args):
    work, env = repo
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=work, env=env,
                          capture_output=True, text=True)


def branches(work):
    return (set(git(work, "branch", "--format=%(refname:short)").split()),
            set(git(work, "ls-remote", "--heads", "origin").replace("refs/heads/", "").split()[1::2]))


def test_without_delete_it_only_prints_the_proof(repo):
    proc = run(repo)
    assert proc.returncode == 0
    assert "local  done: merged in PR #7" in proc.stdout
    assert "remote done: merged in PR #7" in proc.stdout
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_delete_removes_the_local_and_remote_copy(repo):
    proc = run(repo, "--delete")
    assert proc.returncode == 0, proc.stderr
    assert branches(repo[0]) == ({"main"}, {"main"})


def test_a_branch_with_a_commit_after_the_merge_is_kept(repo):
    work, _ = repo
    git(work, "checkout", "-q", "done")
    git(work, "commit", "-q", "--allow-empty", "-m", "more")
    git(work, "checkout", "-q", "main")
    proc = run(repo, "--delete")
    # Work goes on locally, so the merged copy on origin stays as its upstream.
    assert branches(work) == ({"main", "done"}, {"main", "done"})
    assert "keep   local  done" in proc.stdout


def test_new_commits_pushed_by_someone_else_are_kept(repo):
    work, _ = repo
    other = work.parent / "other"
    git(work.parent, "clone", "-q", str(work.parent / "origin.git"), str(other))
    git(other, "checkout", "-q", "done")
    git(other, "commit", "-q", "--allow-empty", "-m", "theirs")
    git(other, "push", "-q", "origin", "done")
    run(repo, "--delete")
    assert "done" in branches(work)[1]


def test_an_unmerged_branch_is_never_listed_for_delete(repo):
    work, env = repo
    env["GH_MERGED"] = "[]"
    proc = run(repo, "--delete")
    assert branches(work) == ({"main", "done"}, {"main", "done"})
    assert "keep   local  done: no merged PR ends" in proc.stdout


def test_a_branch_with_an_open_pr_is_kept(repo):
    repo[1]["GH_OPEN"] = json.dumps([{"number": 9, "headRefName": "done", "baseRefName": "main"}])
    run(repo, "--delete")
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_a_branch_that_is_the_base_of_an_open_pr_is_kept(repo):
    repo[1]["GH_OPEN"] = json.dumps([{"number": 9, "headRefName": "child", "baseRefName": "done"}])
    run(repo, "--delete")
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_a_pr_merged_into_another_branch_is_no_proof(repo):
    env = repo[1]
    env["GH_MERGED"] = env["GH_MERGED"].replace('"main"', '"parent"')
    run(repo, "--delete")
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_a_branch_checked_out_in_a_worktree_is_kept_everywhere(repo):
    work, _ = repo
    git(work, "worktree", "add", "-q", str(work.parent / "wt"), "done")
    run(repo, "--delete")
    assert branches(work) == ({"main", "done"}, {"main", "done"})


def test_the_default_branch_is_never_a_candidate(repo):
    work, env = repo
    env["GH_MERGED"] = json.dumps([{"number": 1, "headRefName": "main", "baseRefName": "main",
                                    "headRefOid": git(work, "rev-parse", "main")}])
    git(work, "checkout", "-q", "done")
    run(repo, "--delete")
    assert "main" in branches(work)[0] and "main" in branches(work)[1]


def test_a_gh_failure_deletes_nothing(repo):
    repo[1]["GH_MERGED"] = "not json"
    proc = run(repo, "--delete")
    assert proc.returncode != 0
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_a_long_lived_branch_is_kept_after_a_release_pr(repo):
    work, env = repo
    git(work, "branch", "-m", "done", "develop")
    git(work, "push", "-q", "origin", "develop")
    env["GH_MERGED"] = env["GH_MERGED"].replace('"done"', '"develop"')
    run(repo, "--delete")
    assert "develop" in branches(work)[0] and "develop" in branches(work)[1]


def test_a_branch_other_prs_were_merged_into_is_kept(repo):
    env = repo[1]
    env["GH_MERGED"] = json.dumps([*json.loads(env["GH_MERGED"]), {
        "number": 5, "headRefName": "child", "headRefOid": "0" * 40, "baseRefName": "done"}])
    run(repo, "--delete")
    assert branches(repo[0]) == ({"main", "done"}, {"main", "done"})


def test_the_default_branch_of_origin_is_kept_when_gh_names_another(repo):
    work, env = repo
    git(work, "remote", "set-head", "origin", "main")
    git(work, "checkout", "-q", "--detach")
    env["GH_REPO_JSON"] = json.dumps({"defaultBranchRef": {"name": "trunk"}})
    env["GH_MERGED"] = json.dumps([{"number": 1, "headRefName": "main", "baseRefName": "trunk",
                                    "headRefOid": git(work, "rev-parse", "main")}])
    run(repo, "--delete")
    assert "main" in branches(work)[0] and "main" in branches(work)[1]


def git_shim(repo, when, action):
    """Run `action` once, just before the script's first git call that contains `when`."""
    work, env = repo
    real = subprocess.run(["which", "git"], capture_output=True, text=True, check=True).stdout.strip()
    shim, flag = work.parent / "bin" / "git", work.parent / "shimmed"
    shim.write_text(f"""#!/bin/sh
case "$*" in *"{when}"*)
  if [ ! -e "{flag}" ]; then : > "{flag}"; {action.replace('GIT', real)}; fi;;
esac
exec {real} "$@"
""")
    shim.chmod(0o755)
    return flag


def new_commit(work, ref):
    return git(work, "commit-tree", f"{ref}^{{tree}}", "-p", ref, "-m", "late")


def test_a_push_that_lands_just_before_the_delete_is_not_lost(repo):
    work, _ = repo
    late = new_commit(work, "done")
    flag = git_shim(repo, "force-with-lease", f"GIT -C {work} push -q origin {late}:refs/heads/done")
    proc = run(repo, "--delete")
    assert flag.exists() and proc.returncode != 0
    assert late in git(work, "ls-remote", "origin", "refs/heads/done")


def test_a_local_commit_that_lands_just_before_the_delete_is_not_lost(repo):
    work, _ = repo
    late = new_commit(work, "done")
    flag = git_shim(repo, "branch -D", f"GIT -C {work} update-ref refs/heads/done {late}")
    proc = run(repo, "--delete")
    assert flag.exists()
    assert git(work, "rev-parse", "done") == late
    assert "gone   local" not in proc.stdout
    assert "done" in branches(work)[1]


def test_a_branch_git_refuses_to_delete_is_kept_and_the_run_goes_on(repo):
    work, _ = repo
    wt = work.parent / "wt"
    git(work, "worktree", "add", "-q", str(wt), "done")
    git(wt, "bisect", "start", "HEAD", "HEAD~1")
    proc = run(repo, "--delete")
    assert proc.returncode == 0, proc.stderr
    assert branches(work) == ({"main", "done"}, {"main", "done"})


def test_a_missing_gh_stops_with_one_line(repo):
    work, env = repo
    (work.parent / "bin" / "gh").unlink()
    env["PATH"] = f"{work.parent / 'bin'}:/usr/bin:/bin"
    proc = run(repo, "--delete")
    assert proc.returncode != 0 and "Traceback" not in proc.stderr
