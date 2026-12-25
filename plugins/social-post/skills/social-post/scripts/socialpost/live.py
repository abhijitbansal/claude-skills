"""Two checks against the real sites: `check` posts nothing; `test` posts and deletes at once."""

import secrets
import struct
import time
import zlib
from types import SimpleNamespace

from . import media
from .common import NAMES, Refused
from .http import Rejected, told


def picture(size=400):
    """A plain square, made here so that nothing of the owner's is uploaded."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\0" + b"\x2b\x5c\x8a" * size) * size
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def _items(video):
    items = [SimpleNamespace(kind="image", mime="image/png", alt="", read=picture)]
    if video:
        info = media.inspect(video)
        if info["kind"] != "video":
            raise Refused("--video needs an MP4")
        items.append(SimpleNamespace(kind="video", mime=info["mime"], alt="", read=lambda: open(video, "rb").read()))
    return items


def check(clients, video, say):
    ok, items = True, _items(video)
    for site, client in clients.items():
        try:
            say(f"{NAMES[site]}: signed in as {client.me()['name']}")
            for item in items:
                client.upload(item)
                say(f"{NAMES[site]}: {item.kind} uploaded, nothing posted")
        except Exception as err:  # one site's trouble must not hide the other's result
            ok = False
            say(f"{NAMES[site]}: {told(err)}")
    return ok


def test_drafts(sites):
    """One line per site, different each time, so that X does not refuse it as a duplicate."""
    out = {}
    for site in sites:
        text = f"Testing a posting tool, this goes away in a moment ({secrets.token_hex(3)})."
        out[site] = SimpleNamespace(text=lambda _, text=text: text, media=[], link=None, link_title=None, ai_media=False)
    return out


def _post_and_delete(site, client, draft, say):
    """True when the post is confirmed gone. From the create call until then, every way out says that it may still be up."""
    client.me()
    started, gone, where = int(time.time()), False, f'"{draft.text(site)}"'
    try:
        try:
            post = client.create(draft, [])
        except Rejected:
            gone = True  # a clear no: there is nothing to delete
            raise
        except Exception as err:
            say(f"{NAMES[site]}: {told(err)}")
            post = client.find(draft, started)
        if post:
            where = post["url"]
            say(f"{NAMES[site]}: posted {where}")
            client.delete(post["id"])
            gone = True
            say(f"{NAMES[site]}: deleted")
        return gone
    finally:
        if not gone:
            say(f"{NAMES[site]}: the test post may be up. Look at your profile and delete it by hand: {where}")


def test(clients, drafts, say):
    ok = True
    for site, client in clients.items():
        try:
            ok = _post_and_delete(site, client, drafts[site], say) and ok
        except Exception as err:
            ok = False
            say(f"{NAMES[site]}: {told(err)}")
    return ok
