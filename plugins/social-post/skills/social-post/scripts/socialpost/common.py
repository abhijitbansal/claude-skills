"""Shared basics: where things live, private atomic writes and the one refusal type."""

import contextlib
import fcntl
import json
import os
import re
import tempfile
from pathlib import Path

HOME = Path.home() / "Library/Application Support/social-post"
SITES = ("x", "linkedin")
NAMES = {"x": "X", "linkedin": "LinkedIn"}


class Refused(Exception):
    """Something the person can fix. The message is safe to print: it never holds a token."""


def private_dir(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)
    return path


def write_private(path, data):
    """Writes a 0600 file in one step, so a crash leaves the old file or the new one."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def write_json(path, value):
    write_private(path, (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode())


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise Refused(f"{path} cannot be read") from err


def first_line(text, limit=200):
    """One printable line of someone else's text."""
    lines = re.sub(r"[^\x20-\x7e\n]", "?", str(text)).strip().split("\n")
    return lines[0][:limit]


@contextlib.contextmanager
def lock(path, busy):
    """Held until the block or the process ends, however it ends."""
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise Refused(busy) from err
        yield


def printable(text):
    """Someone else's text with nothing in it that could steer a terminal."""
    return "".join(ch if ch.isprintable() else "?" for ch in str(text))[:200]
