"""Site pages run only their own scripts: none loads one from another origin, and none is allowed to."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGES = sorted(p for d in ("docs", "site") for p in (ROOT / d).rglob("*.html"))
OUTSIDE_SCRIPT = re.compile(
    r"""<script[^>]*\bsrc=["']?(?:https?:)?//"""      # <script src="https://…">
    r"""|\bimport\s*\(?\s*["'](?:https?:)?//"""        # import '…', import('…')
    r"""|\bimport\b[^;"'<]*\bfrom\s*["'](?:https?:)?//""")  # import x from '…'
SCRIPT_SRC = re.compile(r"""script-src(?:-elem)?\s([^;"]*)""")


def outside_scripts(html):
    """Outside scripts a page loads, and outside sources its Content-Security-Policy allows ('self' and the like are quoted)."""
    allowed = [source for sources in SCRIPT_SRC.findall(html) for source in sources.split() if not source.startswith("'")]
    return [m.group(0) for m in OUTSIDE_SCRIPT.finditer(html)] + allowed


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_script_from_another_site(page):
    assert outside_scripts(page.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("html", [
    '<script src="https://cdn.example/x.js"></script>',
    "<script>import x from '//cdn.example/x.mjs'</script>",
    """<meta content="script-src 'self' https://cdn.example">""",
    """<meta content="script-src 'self' cdn.example; img-src 'self'">""",
])
def test_outside_scripts_are_found(html):
    assert outside_scripts(html)
