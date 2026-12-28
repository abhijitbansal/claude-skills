"""scripts/build_catalog.py: docs/skills-catalog.md is the one list written by hand, and catalog.html is built from it."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_catalog", ROOT / "scripts" / "build_catalog.py")
build_catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_catalog)

LIST = """# Catalog

## demo (plugin)

| Name | Kind | What it does |
| --- | --- | --- |
| `alpha` | skill (mined) | Reads `a < b` and says **so**. |
| `/go` | command | Goes \\| stops. |

## adapters (multi-tool)

| Mode | Target | What it does |
| --- | --- | --- |
| `codex` | `~/.agents` | Not an item. |
"""


@pytest.fixture
def repo(tmp_path):
    for path in ("plugins/demo/skills/alpha/SKILL.md", "plugins/demo/commands/go.md", "plugins/demo/skills/_lib/x.sh"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("x")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/skills-catalog.md").write_text(LIST)
    (tmp_path / "docs/catalog.html").write_text("<main>\n<!-- catalog:start -->\nold\n<!-- catalog:end -->\n</main>\n")
    return tmp_path


def test_items_carry_plugin_kind_and_source(repo):
    items = build_catalog.items(repo)
    assert [(i.plugin, i.name, i.kind, i.source) for i in items] == [
        ("demo", "alpha", "skill", "plugins/demo/skills/alpha/SKILL.md"),
        ("demo", "/go", "command", "plugins/demo/commands/go.md"),
    ]


def test_page_escapes_text_and_keeps_code(repo):
    page = build_catalog.page(repo)
    assert "Reads <code>a &lt; b</code> and says <strong>so</strong>." in page
    assert "Goes | stops." in page
    assert "old" not in page and page.startswith("<main>") and page.endswith("</main>\n")


def test_only_the_exceptions_to_skill_carry_a_label(repo):
    page = build_catalog.page(repo)
    assert page.count('class="kind"') == 1 and '<span class="kind">command</span>' in page


@pytest.mark.parametrize("made", ["plugins/demo/skills/beta/SKILL.md", "plugins/demo/commands/stop.md", "plugins/demo/agents/bot.md",
                                  "plugins/demo/hooks/register.tsx", "tools/clock/README.md"])
def test_something_shipped_but_not_listed_is_an_error(repo, made):
    (repo / made).parent.mkdir(parents=True, exist_ok=True)
    (repo / made).write_text("x")
    with pytest.raises(SystemExit, match=made):
        build_catalog.items(repo)


def test_something_listed_but_not_shipped_is_an_error(repo):
    (repo / "plugins/demo/commands/go.md").unlink()
    with pytest.raises(SystemExit, match="/go"):
        build_catalog.items(repo)


@pytest.mark.parametrize("row, message", [("| `alpha` | skill | Again. |", "listed twice"), ("| `gamma` | skill |", "three cells")])
def test_a_broken_row_is_named(repo, row, message):
    path = repo / "docs/skills-catalog.md"
    path.write_text(path.read_text().replace("| `/go`", row + "\n| `/go`"))
    with pytest.raises(SystemExit, match=message):
        build_catalog.items(repo)


def test_check_fails_on_a_stale_page_and_write_fixes_it(repo):
    assert build_catalog.main(["--check"], root=repo) == 1
    assert build_catalog.main(["--write"], root=repo) == 0
    assert build_catalog.main(["--check"], root=repo) == 0


def test_the_real_catalog_is_current():
    assert build_catalog.main(["--check"]) == 0
