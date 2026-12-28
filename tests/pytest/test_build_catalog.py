"""scripts/build_catalog.py: docs/skills-catalog.md is the one list written by hand, and every list on the site is built from it."""
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_catalog", ROOT / "scripts" / "build_catalog.py")
build_catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_catalog)

LIST = """# Catalog

## demo (plugin)

| Name | Kind | Group | Title | What it does |
| --- | --- | --- | --- | --- |
| `go` | skill (mined) | Reading | Read & say | Reads `a < b` and says **so**. |
| `/go` | command | Commands | Go now | Goes \\| stops. |

## adapters (multi-tool)

| Mode | Target | What it does |
| --- | --- | --- |
| `codex` | `~/.agents` | Not an item. |
"""


@pytest.fixture
def repo(tmp_path):
    for path in ("plugins/demo/skills/go/SKILL.md", "plugins/demo/commands/go.md", "plugins/demo/skills/_lib/x.sh"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("x")
    (tmp_path / "docs/features").mkdir(parents=True)
    (tmp_path / "site").mkdir()
    (tmp_path / "docs/skills-catalog.md").write_text(LIST)
    (tmp_path / "docs/catalog.html").write_text("<main>\n<!-- catalog:start -->\nold\n<!-- catalog:end -->\n</main>\n")
    (tmp_path / "docs/features/demo.html").write_text("<main>\n<!-- skills:demo:start -->\n<!-- skills:demo:end -->\n</main>\n")
    (tmp_path / "site/index.html").write_text(
        "<!-- plates:start -->\n<!-- plates:end -->\n<!-- skills:demo:start -->\n<!-- skills:demo:end -->\n")
    return tmp_path


def built(repo, page):
    return build_catalog.pages(repo)[page]


def test_items_carry_plugin_kind_and_source(repo):
    items = build_catalog.items(repo)
    assert [(i.plugin, i.name, i.kind, i.source) for i in items] == [
        ("demo", "go", "skill", "plugins/demo/skills/go/SKILL.md"),
        ("demo", "/go", "command", "plugins/demo/commands/go.md"),
    ]


def test_page_escapes_text_and_keeps_code(repo):
    page = built(repo, "docs/catalog.html")
    assert "Reads <code>a &lt; b</code> and says <strong>so</strong>." in page
    assert "Goes | stops." in page
    assert "old" not in page and page.startswith("<main>") and page.endswith("</main>\n")


def test_only_the_exceptions_to_skill_carry_a_label(repo):
    page = built(repo, "docs/catalog.html")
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


@pytest.mark.parametrize("row, message", [("| `go` | skill | Reading | Again | Again. |", "listed twice"), ("| `gamma` | skill |", "five cells"),
                                          ("| `gamma` | skill | | Title | Text. |", "empty cell")])
def test_a_broken_row_is_named(repo, row, message):
    path = repo / "docs/skills-catalog.md"
    path.write_text(path.read_text().replace("| `/go`", row + "\n| `/go`"))
    with pytest.raises(SystemExit, match=message):
        build_catalog.items(repo)


def test_the_home_page_links_each_title_to_its_place_on_the_plugin_page(repo):
    home, plugin = built(repo, "site/index.html"), built(repo, "docs/features/demo.html")
    links = re.findall(r'href="../docs/features/demo.html#([^"]+)"', home)
    ids = re.findall(r'<li id="([^"]+)"', plugin)
    assert links == ids and len(set(ids)) == 2, "a skill and a command of the same name need their own places"
    assert "Read &amp; say" in home and "<code>/go</code>" in home and "Reads" not in home
    assert "Read &amp; say" in plugin and "Reads <code>a &lt; b</code>" in plugin


def test_groups_keep_the_order_of_the_list_and_link_from_the_top(repo):
    plugin = built(repo, "docs/features/demo.html")
    assert re.findall(r"<h2>([^<]+)</h2>", plugin) == ["Reading", "Commands"]
    assert re.findall(r'href="#([^"]+)"', plugin) == re.findall(r'<section class="group" id="([^"]+)"', plugin)


def test_the_home_page_has_one_plate_for_each_item(repo):
    assert built(repo, "site/index.html").count("<i") == 2


@pytest.mark.parametrize("page", ["site/index.html", "docs/features/demo.html", "docs/catalog.html"])
def test_a_page_that_lost_its_marker_is_an_error(repo, page):
    (repo / page).write_text("<main></main>")
    with pytest.raises(SystemExit, match=page):
        build_catalog.pages(repo)


def test_check_fails_on_a_stale_page_and_write_fixes_it(repo):
    assert build_catalog.main(["--check"], root=repo) == 1
    assert build_catalog.main(["--write"], root=repo) == 0
    assert build_catalog.main(["--check"], root=repo) == 0


@pytest.mark.parametrize("text, shown", [
    ("`plugins/**/skills/**`", "<code>plugins/**/skills/**</code>"),
    ("**`a`** and **b `c` d**", "<strong><code>a</code></strong> and <strong>b <code>c</code> d</strong>"),
    ("`--all **`", '<code class="flag">--all **</code>'),
])
def test_stars_inside_code_stay_as_written(text, shown):
    assert build_catalog._inline(text) == shown


def test_the_real_catalog_is_current():
    assert build_catalog.main(["--check"]) == 0


def test_the_catalog_search_finds_error_messages():
    """The page invites people to paste an error message; the plain texts no longer hold them."""
    page = (ROOT / "docs/catalog.html").read_text(encoding="utf-8")
    searched = " ".join(re.findall(r' data-search="([^"]*)"', page))
    assert page.count(' data-search="') == len(build_catalog.items())
    for error in ("NSInvalidArgumentException", "VNDetectBarcodesRequest", "0x8BADF00D", "AsyncRenderer"):
        assert error in searched, error
