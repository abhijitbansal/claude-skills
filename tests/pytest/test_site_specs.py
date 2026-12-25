"""smokejumper/specs/specs.yaml covers every page of the staged site, and every spec gates."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "smokejumper" / "specs" / "specs.yaml"
CONFIG = ROOT / "smokejumper.config.yaml"


def _site_routes():
    """Deployed route of each HTML page (the copy list of pages.yml)."""
    docs = ROOT / "docs"
    pages = [*docs.glob("*.html"), *docs.glob("features/*.html"),
             *docs.glob("features/showcase/**/*.html"), docs / "second-wind" / "index.html"]
    return {"/"} | {"/" + p.relative_to(docs).as_posix() for p in pages}


def test_every_page_has_a_spec_or_is_excluded():
    specs = re.findall(r"^  route: (\S+)$", SPECS.read_text(), re.M)
    excluded = re.findall(r"^  - (/\S+)$", CONFIG.read_text(), re.M)
    assert len(specs) == len(set(specs))
    assert set(specs) | set(excluded) == _site_routes()


def test_every_spec_is_approved():
    entries = re.split(r"^(?=[a-z0-9-]+:$)", SPECS.read_text(), flags=re.M)[1:]
    assert entries
    drafts = [e.split(":")[0] for e in entries if "\n  status: approved\n" not in e]
    assert drafts == [], "a draft spec never fails the run"
