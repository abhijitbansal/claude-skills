"""claude-setup.toml and templates/user-settings.json agree."""
import json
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


def test_the_settings_template_enables_every_plugin_setup_installs():
    # The dotfiles step copies the template after the plugins are installed, and local_plugins only
    # updates what is there, so a plugin missing from this list ends up off.
    enabled = {name for name, on in SETTINGS["enabledPlugins"].items() if on}
    listed = {f"{p['name']}@{p['marketplace']}" for p in TOML["plugins"]}
    assert enabled == listed | {f"{name}@claude-skills" for name in SELF}


def test_the_skills_left_out_for_an_audit_flag_stay_out():
    left_out = set(TOML["capture"]["left_out_skills"])
    assert left_out and left_out.isdisjoint(s["name"] for s in TOML["skills"])


def test_the_settings_template_names_no_home_directory():
    assert "/Users/" not in json.dumps(SETTINGS)
