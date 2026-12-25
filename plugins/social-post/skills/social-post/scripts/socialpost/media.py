"""Checks a picture or video by its bytes, against the tighter of the two sites' limits."""

import struct
from pathlib import Path

from .common import Refused

MAX_IMAGE = 5_000_000
MIN_VIDEO, MAX_VIDEO = 75_000, 500_000_000
MIN_SECONDS, MAX_SECONDS = 3, 20 * 60


def _boxes(f, end):
    """The (type, start of data, end) of each MP4 box from the current position."""
    while f.tell() + 8 <= end:
        start = f.tell()
        size, kind = struct.unpack(">I4s", f.read(8))
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
        stop = end if size == 0 else start + size
        if stop <= start + 7 or stop > end:
            return
        yield kind, f.tell(), stop
        f.seek(stop)


def _seconds(f, size):
    for kind, _, stop in _boxes(f, size):
        if kind != b"moov":
            continue
        for inner, start, _ in _boxes(f, stop):
            if inner == b"mvhd":
                f.seek(start)
                data = f.read(32)
                scale, length = struct.unpack(">IQ", data[20:32]) if data[0] == 1 else struct.unpack(">II", data[12:20])
                return length / scale if scale else None
    return None


def inspect(path):
    path = Path(path)
    if not path.is_file():
        raise Refused(f"{path} is not a file")
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(12)
        mime = "image/png" if head.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if head.startswith(b"\xff\xd8\xff") else None
        if mime:
            if size > MAX_IMAGE:
                raise Refused(f"{path} is over 5 MB")
            return {"kind": "image", "mime": mime, "size": size}
        if head[4:8] != b"ftyp":
            raise Refused(f"{path} is not a PNG, JPEG or MP4")
        f.seek(0)
        try:
            seconds = _seconds(f, size)
        except (struct.error, IndexError) as err:
            raise Refused(f"{path} is damaged or cut short") from err
    if not MIN_VIDEO <= size <= MAX_VIDEO:
        raise Refused(f"{path} must be between 75 KB and 500 MB")
    if seconds is None or not MIN_SECONDS <= seconds <= MAX_SECONDS:
        raise Refused(f"{path} must be between 3 seconds and 20 minutes long")
    return {"kind": "video", "mime": "video/mp4", "size": size, "seconds": seconds}
