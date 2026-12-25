"""Two checks against the real sites: `check` posts nothing; `test` posts and deletes at once."""

import hashlib
import secrets
import struct
import zlib
from types import SimpleNamespace

from . import media
from .common import NAMES, Refused
from .http import NoAnswer, Rejected

ERRORS = (NoAnswer, Rejected, Refused)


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
        except ERRORS as err:
            ok = False
            say(f"{NAMES[site]}: {err}")
    return ok


def _test_draft(site):
    tag = secrets.token_hex(3)
    text = f"Testing a posting tool, this goes away in a moment ({tag})."
    return SimpleNamespace(id=f"test-{hashlib.sha256(tag.encode()).hexdigest()[:12]}", text=lambda _: text, media=[], link=None, link_title=None, ai_media=False)


def test(clients, say):
    ok = True
    for site, client in clients.items():
        name, draft, post = NAMES[site], _test_draft(site), None
        try:
            client.me()
            try:
                post = client.create(draft, [])
            except NoAnswer as err:
                say(f"{name}: {err}")
                post = client.find(draft)
                if post is None:
                    ok = False
                    say(f"{name}: the test post may be there. Look, and delete it by hand: \"{draft.text(site)}\"")
                    continue
            say(f"{name}: posted {post['url']}")
            client.delete(post["id"])
            say(f"{name}: deleted")
        except ERRORS as err:
            ok = False
            say(f"{name}: {err}")
            if post:
                say(f"{name}: the test post is still up. Delete it by hand: {post['url']}")
    return ok
