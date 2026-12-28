"""Site pages run only their own scripts: none loads one from another origin, and none is allowed to."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGES = sorted(p for d in ("docs", "site") for p in (ROOT / d).rglob("*.html"))
OUTSIDE_SCRIPT = re.compile(
    r"""<script[^>]*\bsrc=["']?(?:https?:)?//"""      # <script src="https://…">
    r"""|\bimport\s*\(?\s*["'](?:https?:)?//"""        # import '…', import('…')
    r"""|\bimport\b[^;"'<]*\bfrom\s*["'](?:https?:)?//"""  # import x from '…'
    r"""|script-src[^;"]*https?:""")                   # a Content-Security-Policy that allows one


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_script_from_another_site(page):
    found = OUTSIDE_SCRIPT.search(page.read_text(encoding="utf-8"))
    assert not found, f"loads a script from another site: {found.group(0)[:120]}"
