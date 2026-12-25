"""scripts/site_server.py: Range requests and parallel connections, as GitHub Pages serves them."""
import functools
import importlib.util
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "site_server.py"
spec = importlib.util.spec_from_file_location("site_server", SCRIPT)
site_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_server)


@pytest.mark.parametrize("header, expected", [
    (None, None), ("bytes=0-3", (0, 3)), ("bytes=4-", (4, 9)), ("bytes=-2", (8, 9)),
    ("bytes=0-99", (0, 9)), ("bytes=10-", "unsatisfiable"), ("bytes=-0", "unsatisfiable"),
    ("bytes=5-2", None), ("bytes=-", None), ("bytes=0-1,4-5", None), ("items=0-1", None),
])
def test_parse_range(header, expected):
    assert site_server.parse_range(header, 10) == expected


@pytest.fixture
def url(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"0123456789")
    handler = functools.partial(site_server.Handler, directory=str(tmp_path))
    server = site_server.Server(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/a.txt"
    server.shutdown()
    server.server_close()


def _get(url, header=None):
    request = urllib.request.Request(url, headers={"Range": header} if header else {})
    with urllib.request.urlopen(request, timeout=5) as r:
        return r.status, r.read(), r.headers


def test_serves_whole_and_partial_files(url):
    assert _get(url)[:2] == (200, b"0123456789")
    status, body, headers = _get(url, "bytes=2-4")
    assert (status, body, headers["Content-Range"]) == (206, b"234", "bytes 2-4/10")
    with pytest.raises(urllib.error.HTTPError) as e:
        _get(url, "bytes=10-")
    assert e.value.code == 416


def test_backlog_holds_the_connections_of_several_browser_pages():
    assert site_server.Server.request_queue_size >= 64
