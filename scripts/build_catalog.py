#!/usr/bin/env python3
"""Build every list on the site from docs/skills-catalog.md.

The Markdown list is the only one written by hand: one table row per skill,
command, agent, hook, mod or extension, under the heading of its plugin. This
script puts it between the markers of three kinds of page: the catalog
(catalog:start), the home page (skills:<plugin>:start, plates:start) and each
plugin's own page (skills:<plugin>:start). It refuses when something is shipped
but not listed, or listed but not shipped.

Run: python3 scripts/build_catalog.py [--check | --write]
"""
import argparse
import html
import re
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
LIST = "docs/skills-catalog.md"
CATALOG, HOME, FEATURE = "docs/catalog.html", "site/index.html", "docs/features/{plugin}.html"
MARKER = re.compile(r"<!-- (\S+):start -->.*?<!-- \1:end -->", re.S)
COLUMNS = ("Name", "Kind", "Group", "Title", "What it does")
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
    group: str
    title: str
    text: str
    source: str
    root: Path

    @property
    def place(self):
        """Its id on the plugin's page. A command and a skill can share a name."""
        return "command-" + self.name[1:] if self.name.startswith("/") else self.name


def _rows(markdown):
    """(plugin, name, kind, group, title, text) of each row of a table whose first column is Name."""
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
            if len(cells) != len(COLUMNS):
                raise SystemExit(f"{LIST}: this row needs five cells ({', '.join(COLUMNS)}): {line}")
            if not all(cells):
                raise SystemExit(f"{LIST}: this row has an empty cell: {line}")
            yield plugin, cells[0].strip("`"), cells[1].split(" ")[0], *cells[2:]


def items(root=ROOT):
    found, problems = [], []
    for plugin, name, kind, group, title, text in _rows((root / LIST).read_text(encoding="utf-8")):
        if kind not in SOURCES:
            problems.append(f"{name}: unknown kind {kind!r} (known: {', '.join(SOURCES)})")
            continue
        source = SOURCES[kind].format(plugin=plugin, name=name.lstrip("/"))
        if not (root / source).is_file():
            problems.append(f"{name} is listed under {plugin}, but {source} does not exist")
        if any(item.source == source for item in found):
            problems.append(f"{name} is listed twice under {plugin}")
        found.append(Item(plugin, name, kind, group, title, text, source, root))
    listed = {item.source for item in found}
    shipped = {p.relative_to(root).as_posix() for pattern in SHIPPED for p in root.glob(pattern)}
    problems += [f"{path} has no row in {LIST}" for path in sorted(shipped - listed)]
    if problems:
        raise SystemExit("\n".join(problems))
    return found


def _inline(text):
    text = html.escape(text, quote=False)
    spans = re.findall(r"`([^`]+)`", text)
    text = re.sub(r"`[^`]+`", "\0", text)   # code is set aside, so ** in a path is not read as bold
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    for span in spans:
        kind = ' class="flag"' if span.startswith("--") else ""   # a flag is not split at its dashes
        text = text.replace("\0", f"<code{kind}>{span}</code>", 1)
    return text


def _by(found, key):
    """{key: [items]}, in the order of the list."""
    out = {}
    for item in found:
        out.setdefault(getattr(item, key), []).append(item)
    return out


def _slug(text):
    return "group-" + re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _kind(item):
    return f' <span class="kind">{item.kind}</span>'


def _description(item):
    """The one-line description in the item's own file: it holds the error messages people search for."""
    found = re.search(r"^description: *(.+)$", (item.root / item.source).read_text(encoding="utf-8"), re.M)
    return found[1].strip("\"'").replace('\\"', '"') if found else ""


def _entry(item, place=True):
    """One item in full: what the catalog and the plugin's page show."""
    where = f' id="{item.place}"' if place else f' data-search="{html.escape(_description(item))}"'
    label = "" if item.kind == "skill" else _kind(item)
    return (f'<li{where} data-kind="{item.kind}"><h3>{_inline(item.title)}</h3><p>{_inline(item.text)}</p>'
            f'<p class="src"><a href="{GITHUB}{item.source}">{html.escape(item.name)}</a>{label}</p></li>')


def _catalog(found):
    return [f'<section class="group"><h2>{plugin}</h2><ul class="skills">\n' + "\n".join(_entry(i, place=False) for i in rows)
            + "\n</ul></section>" for plugin, rows in _by(found, "plugin").items()]


def _feature(found):
    groups = _by(found, "group")
    jump = "".join(f'<a href="#{_slug(name)}">{_inline(name)}</a>' for name in groups)
    return [f'<nav class="jump" aria-label="Skills by group">{jump}</nav>'] + [
        f'<section class="group" id="{_slug(name)}"><h2>{_inline(name)}</h2><ul class="skills">\n' + "\n".join(map(_entry, rows))
        + "\n</ul></section>" for name, rows in groups.items()]


def _index(found):
    """Titles only, each linked to its place on the plugin's page."""
    out = ['<div class="index">']
    for name, rows in _by(found, "group").items():
        links = "\n".join(
            f'<li><a href="../{FEATURE.format(plugin=i.plugin)}#{i.place}">'
            f'{f"<code>{i.name}</code>" if i.kind == "command" else ""}{_inline(i.title)}{_kind(i) if i.kind in ("agent", "hook") else ""}</a></li>' for i in rows)
        out.append(f"<section><h3>{_inline(name)}</h3><ul>\n{links}\n</ul></section>")
    return out + ["</div>"]


def _plates(found):
    """The field behind the headline: one plate for each item, a few of them lit."""
    return ["".join(f'<i class="w{k * 7 % 5}{" hot" if k % 17 == 8 else ""}"></i>' for k in range(len(found)))]


def pages(root=ROOT):
    """{page: its text with fresh lists}."""
    found = items(root)
    plugins = _by(found, "plugin")
    # A plugin with one item needs no list: its page and its place on the home page are about that item.
    listed = {plugin: rows for plugin, rows in plugins.items() if len(rows) > 1}
    wanted = {CATALOG: {"catalog": _catalog(found)},
              HOME: {"plates": _plates(found), **{f"skills:{p}": _index(rows) for p, rows in listed.items()}},
              **{FEATURE.format(plugin=p): {f"skills:{p}": _feature(rows)} for p, rows in listed.items()}}
    out = {}
    for page, lists in wanted.items():
        if not (root / page).is_file():
            raise SystemExit(f"{page} does not exist: a plugin with more than one item needs its own page")
        text = (root / page).read_text(encoding="utf-8")
        there = [m.group(1) for m in MARKER.finditer(text)]
        if sorted(there) != sorted(lists):
            raise SystemExit(f"{page} needs one <!-- name:start --> and <!-- name:end --> for each of: {', '.join(lists)}")
        out[page] = MARKER.sub(lambda m: "\n".join([f"<!-- {m[1]}:start -->", *lists[m[1]], f"<!-- {m[1]}:end -->"]), text)
    return out


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail when a page is stale (the default)")
    mode.add_argument("--write", action="store_true", help="update the pages")
    args = parser.parse_args(argv)
    stale = {page: text for page, text in pages(root).items() if text != (root / page).read_text(encoding="utf-8")}
    if args.write:
        for page, text in stale.items():
            (root / page).write_text(text, encoding="utf-8")
        print("wrote " + ", ".join(stale) if stale else "every page is current")
        return 0
    if stale:
        print(f"stale: {', '.join(stale)}. Run python3 scripts/build_catalog.py --write")
        return 1
    print("every page is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
