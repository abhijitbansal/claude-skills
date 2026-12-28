"""The site lists everything, its own text stays short, and no address that was ever public goes dead."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS = ["cache-clock", "core-workflow", "ios-dev", "session-compass", "social-post"]
SHOWCASE = "features/showcase/cache-clock/"
MOVED = {
    "machine-setup.html": "blob/main/USAGE.md",
    "features/mods.html": "session-compass.html",
    "features/portable-artifacts.html": "https://abhijitbansal.github.io/portable-artifacts/",
    SHOWCASE + "diagram/cache-clock-architecture.html": "../how-it-works.html",
    SHOWCASE + "diagram-flow/cache-clock-flow.html": "../how-it-works.html",
    SHOWCASE + "diagram-flow/cache-clock-flow-clock.html": "../how-it-works.html",
    SHOWCASE + "diagram-flow/cache-clock-flow-report.html": "../how-it-works.html",
    SHOWCASE + "diagram-install/cache-clock-install.html": "../how-it-works.html",
}
RETIRED = ["features/second-wind.html", "features/prompt-craft.html", "features/linear-pm.html", "second-wind/index.html"]


def words(path):
    """Words written by hand: the lists between the build markers do not count."""
    body = (ROOT / path).read_text(encoding="utf-8").split("<body>")[1]
    body = re.sub(r"<!-- (\S+):start -->.*?<!-- \1:end -->", " ", body, flags=re.S)
    return len(re.sub(r"<[^>]+>", " ", body).split())


def test_the_home_page_text_stays_short():
    assert words("site/index.html") <= 350


@pytest.mark.parametrize("name", PRODUCTS)
def test_a_product_page_text_stays_short_and_is_on_the_home_page(name):
    assert words(f"docs/features/{name}.html") <= 500
    assert f'href="../docs/features/{name}.html"' in (ROOT / "site/index.html").read_text(encoding="utf-8")


def test_the_architecture_diagram_is_drawn_in_the_page():
    text = (ROOT / "docs/architecture.html").read_text(encoding="utf-8")
    assert 'class="arch"' in text and "marketplace.json" in text and "mermaid" not in text.lower()
    assert 'http-equiv="refresh"' not in text


def test_each_cache_clock_timeline_has_a_phone_version():
    text = (ROOT / "docs" / SHOWCASE / "how-it-works.html").read_text(encoding="utf-8")
    wide, narrow = (re.findall(rf'<svg class="{kind}"[^>]*aria-label="([^"]+)"', text) for kind in ("wide", "narrow"))
    assert len(wide) == 2 and wide == narrow
    drawn = lambda kind: [sorted(set(re.findall(r"\d[\d,]*", " ".join(re.findall(r"<text[^>]*>([^<]+)", body)))))
                          for body in re.findall(rf'<svg class="{kind}".*?</svg>', text, re.S)]
    assert drawn("wide") == drawn("narrow"), "the phone drawing must show the same numbers"
    assert len(re.findall(r"<svg[^>]*role=.img", text)) == 4, "a drawing without a phone version would be cut off"


def test_a_video_on_the_home_page_loads_only_when_scrolled_to():
    videos = re.findall(r"<video[^>]*>", (ROOT / "site/index.html").read_text(encoding="utf-8"))
    assert videos
    for tag in videos:
        assert " data-src=" in tag and " data-poster=" in tag and not re.search(r"\s(src|poster|autoplay)\b", tag)


@pytest.mark.parametrize("page", sorted(p.relative_to(ROOT).as_posix() for p in [ROOT / "site/index.html", *(ROOT / "docs").rglob("*.html")]))
def test_every_page_with_the_site_style_has_both_themes_and_the_switch(page):
    text = (ROOT / page).read_text(encoding="utf-8")
    if "assets/site.css" in text or "assets/theme.js" in text:
        assert "assets/theme.js" in text and text.count('class="theme"') == 1


def test_the_home_page_links_the_catalog():
    assert 'href="../docs/catalog.html"' in (ROOT / "site/index.html").read_text(encoding="utf-8")


def test_the_setup_redirect_lands_on_a_heading():
    assert "USAGE.md#bootstrap-a-fresh-machine" in (ROOT / "docs/machine-setup.html").read_text(encoding="utf-8")
    assert "\n## Bootstrap a fresh machine\n" in (ROOT / "USAGE.md").read_text(encoding="utf-8")


def test_every_plugin_in_this_repo_has_a_page():
    plugins = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))["plugins"]
    assert {p["name"] for p in plugins if isinstance(p["source"], str)} <= set(PRODUCTS)


@pytest.mark.parametrize("old, new", MOVED.items())
def test_a_moved_page_redirects(old, new):
    text = (ROOT / "docs" / old).read_text(encoding="utf-8")
    target = re.search(r'http-equiv="refresh" content="\d; url=([^"]+)"', text).group(1)
    assert new in target
    if not target.startswith("https://"):
        assert (ROOT / "docs" / old).parent.joinpath(target).is_file()


@pytest.mark.parametrize("page", RETIRED)
def test_a_retired_page_says_so_and_links_the_last_version(page):
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    assert "was retired" in text and "tree/pre-slim-2026-12/" in text


def test_every_local_link_and_file_exists():
    broken = []
    pages = [ROOT / "site/index.html", *(ROOT / "docs").glob("*.html"), *(ROOT / "docs/features").rglob("*.html"), ROOT / "docs/second-wind/index.html"]
    for page in pages:
        for link in re.findall(r'(?:href|src|poster)="([^"#]+)', page.read_text(encoding="utf-8")):
            if re.match(r"[a-z]+:", link):
                continue
            # pages.yml deploys no Markdown, so a local link to it would be dead on the live site.
            if link.endswith(".md") or not (page.parent / link).is_file():
                broken.append(f"{page.relative_to(ROOT)}: {link}")
    assert not broken, "\n".join(broken)
