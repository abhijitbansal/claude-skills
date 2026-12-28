#!/usr/bin/env python3
"""Build the list in docs/catalog.html from docs/skills-catalog.md.

The Markdown list is the only one written by hand: one table row per skill,
command, agent, hook, mod or extension, under the heading of its plugin. This
script puts it between the catalog:start and catalog:end markers of the page,
and refuses when something is shipped but not listed, or listed but not shipped.

Run: python3 scripts/build_catalog.py [--check | --write]
"""
import argparse
import html
import re
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
LIST = "docs/skills-catalog.md"
PAGE = "docs/catalog.html"
START, END = "<!-- catalog:start -->", "<!-- catalog:end -->"
GITHUB = "https://github.com/abhijitbansal/claude-skills/blob/main/"
SOURCES = {
    "skill": "plugins/{plugin}/skills/{name}/SKILL.md",
    "command": "plugins/{plugin}/commands/{name}.md",
    "agent": "plugins/{plugin}/agents/{name}.md",
    "hook": "plugins/{plugin}/hooks/{name}.sh",
    "mod": "plugins/{plugin}/hooks/register.tsx",
    "extension": "tools/{plugin}/README.md",
}
# Kinds whose files can be counted, so a missing row is noticed.
SHIPPED = ("plugins/*/skills/*/SKILL.md", "plugins/*/commands/*.md", "plugins/*/agents/*.md", "plugins/*/hooks/*.sh",
           "plugins/*/hooks/register.tsx", "tools/*/README.md")


class Item(NamedTuple):
    plugin: str
    name: str
    kind: str
    text: str
    source: str


def _rows(markdown):
    """(plugin, name, kind, text) of each row of a table whose first column is Name."""
    plugin, listing = None, False
    for line in markdown.splitlines():
        if line.startswith("## "):
            plugin = line[3:].split(" (")[0].strip()
        if not line.startswith("|"):
            listing = False
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        if cells[0] == "Name":
            listing = True
        elif listing and not set(cells[0]) <= set("-: "):
            if len(cells) != 3:
                raise SystemExit(f"{LIST}: this row needs three cells: {line}")
            yield plugin, cells[0].strip("`"), cells[1].split(" ")[0], cells[2]


def items(root=ROOT):
    found, problems = [], []
    for plugin, name, kind, text in _rows((root / LIST).read_text(encoding="utf-8")):
        if kind not in SOURCES:
            problems.append(f"{name}: unknown kind {kind!r} (known: {', '.join(SOURCES)})")
            continue
        source = SOURCES[kind].format(plugin=plugin, name=name.lstrip("/"))
        if not (root / source).is_file():
            problems.append(f"{name} is listed under {plugin}, but {source} does not exist")
        if any(item.source == source for item in found):
            problems.append(f"{name} is listed twice under {plugin}")
        found.append(Item(plugin, name, kind, text, source))
    listed = {item.source for item in found}
    shipped = {p.relative_to(root).as_posix() for pattern in SHIPPED for p in root.glob(pattern)}
    problems += [f"{path} has no row in {LIST}" for path in sorted(shipped - listed)]
    if problems:
        raise SystemExit("\n".join(problems))
    return found


def _inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)


def page(root=ROOT):
    """The whole catalog page, with a fresh list."""
    out, plugin = [], None
    for item in items(root):
        if item.plugin != plugin:
            if plugin:
                out.append("</ul></section>")
            plugin = item.plugin
            out.append(f'<section class="group"><h2>{plugin}</h2><ul class="items">')
        label = "" if item.kind == "skill" else f' <span class="kind">{item.kind}</span>'
        out.append(
            f'<li data-kind="{item.kind}"><h3><a href="{GITHUB}{item.source}">{html.escape(item.name)}</a>{label}</h3>'
            f'<p>{_inline(item.text)}</p></li>')
    out.append("</ul></section>")
    old = (root / PAGE).read_text(encoding="utf-8")
    if old.count(START) != 1 or old.count(END) != 1:
        raise SystemExit(f"{PAGE} needs one {START} and one {END}")
    head, rest = old.split(START)
    return "\n".join([head + START, *out, END]) + rest.split(END)[1]


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail when the page is stale (the default)")
    mode.add_argument("--write", action="store_true", help="update the page")
    args = parser.parse_args(argv)
    fresh = page(root)
    if args.write:
        (root / PAGE).write_text(fresh, encoding="utf-8")
        print(f"wrote {PAGE}")
        return 0
    if fresh != (root / PAGE).read_text(encoding="utf-8"):
        print(f"{PAGE} is stale: run python3 scripts/build_catalog.py --write")
        return 1
    print(f"{PAGE} is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
