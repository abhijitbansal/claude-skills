"""claude-setup.toml, templates/user-settings.json and the page that counts them agree."""
import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOML = tomllib.loads((ROOT / "claude-setup.toml").read_text())
SETTINGS = json.loads((ROOT / "templates" / "user-settings.json").read_text())
SELF = {p["name"] for p in json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())["plugins"]}


def test_every_plugin_comes_from_a_listed_marketplace():
    listed = {m["name"] for m in TOML["marketplaces"]} | {"claude-plugins-official"}
    assert [p["name"] for p in TOML["plugins"] if p["marketplace"] not in listed] == []


def test_every_marketplace_has_a_plugin():
    used = {p["marketplace"] for p in TOML["plugins"]}
    assert [m["name"] for m in TOML["marketplaces"] if m["name"] not in used] == []


def test_the_toml_leaves_this_repos_plugins_to_the_local_plugins_step():
    assert [p["name"] for p in TOML["plugins"] if p["name"] in SELF] == []


def test_the_settings_template_enables_exactly_the_plugins_setup_installs_from_the_toml():
    # The dotfiles step copies the template after the plugins are installed, so a stale list turns them off.
    enabled = {name for name, on in SETTINGS["enabledPlugins"].items() if on}
    assert enabled == {f"{p['name']}@{p['marketplace']}" for p in TOML["plugins"]}


def test_the_settings_template_names_no_home_directory():
    assert "/Users/" not in json.dumps(SETTINGS)


def test_the_machine_setup_page_counts_match_the_toml():
    html = (ROOT / "docs" / "machine-setup.html").read_text()
    for section in ("marketplaces", "plugins", "skills"):
        found = re.search(rf"\[\[{section}\]\]</span><span class=\"dc\"><b>×(\d+)</b>", html)
        assert found and int(found.group(1)) == len(TOML[section]), section
