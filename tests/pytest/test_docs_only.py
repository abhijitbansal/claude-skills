"""scripts/docs_only.py: which PRs may skip the slow macOS steps, and that test.yml asks it."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "docs_only.py"


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    for name in ("setup/setup.sh", "docs/a.html", "plugins/x/README.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(f"{name}\n" * 5)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    _git(tmp_path, "checkout", "-qb", "pr")
    return tmp_path


def _heavy(repo, *names, base="main", head="pr"):
    for name in names:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text("changed\n")
    if names:
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "change")
    r = subprocess.run([sys.executable, str(SCRIPT), base, head], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_docs_site_and_top_level_markdown_skip(repo):
    assert _heavy(repo, "docs/a.html", "docs/features/b.html", "site/og.png",
                  "smokejumper/specs/specs.yaml", "README.md") == "heavy=false"


@pytest.mark.parametrize("name", [
    "setup/setup.sh", "plugins/x/README.md", "tests/bats/a.bats", ".github/workflows/test.yml",
    "claude-setup.toml", "docsx/a.md", "CLAUDE.md", "scripts/docs/a.md",
])
def test_anything_else_beside_docs_runs_everything(repo, name):
    assert _heavy(repo, "docs/a.html", name) == "heavy=true"


def test_moving_code_into_docs_runs_everything(repo):
    _git(repo, "mv", "setup/setup.sh", "docs/setup.sh")
    _git(repo, "commit", "-qm", "move")
    assert _heavy(repo) == "heavy=true"


def test_only_the_prs_own_changes_count(repo):
    _heavy(repo, "docs/a.html")
    _git(repo, "checkout", "-q", "main")
    (repo / "setup/setup.sh").write_text("newer main\n")
    _git(repo, "commit", "-qam", "main moved")
    assert _heavy(repo) == "heavy=false"


def test_an_empty_or_unreadable_diff_runs_everything(repo):
    assert _heavy(repo) == "heavy=true"
    assert _heavy(repo, base="0" * 40) == "heavy=true"


def test_the_workflow_skips_on_macos_only():
    text = (ROOT / ".github" / "workflows" / "test.yml").read_text()
    scope = text[text.index("- name: docs-only check"):]
    scope = scope[:scope.index("\n\n")]
    assert "runner.os == 'macOS' && github.event_name == 'pull_request'" in scope
    assert "scripts/docs_only.py" in scope
    for step in ("bats", "pytest", "shellcheck", "install bats + shellcheck (macOS)", "install pytest",
                 "install uv"):
        body = text[text.index(f"- name: {step}\n"):]
        assert "steps.scope.outputs.heavy != 'false'" in body[:body.index("run:")], step
