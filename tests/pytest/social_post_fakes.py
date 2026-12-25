"""Shared helpers for the social-post tests: the import path, tiny media files and local stand-ins for both sites."""

import json
import struct
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "plugins/social-post/skills/social-post"
sys.path.insert(0, str(SKILL / "scripts"))


def png(path, size=200):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + b"\x20\x40\x60" * size for _ in range(size))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def mp4(path, seconds=10, size=100_000):
    """A file with just the boxes the tool reads: ftyp, moov/mvhd and padding."""
    def box(kind, data):
        return struct.pack(">I", 8 + len(data)) + kind + data

    mvhd = box(b"mvhd", bytes(12) + struct.pack(">II", 1000, int(seconds * 1000)) + bytes(80))
    head = box(b"ftyp", b"isom\0\0\0\0isom") + box(b"moov", mvhd)
    path.write_bytes(head + box(b"mdat", bytes(size - len(head) - 8)))
    return path


class FakeSite:
    """A loopback server. `routes` maps (method, path prefix) to a function of the request that returns (status, headers, body), or None to drop the connection."""

    def __init__(self):
        self.requests, self.routes = [], {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _serve(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                req = {"method": self.command, "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
                outer.requests.append(req)
                matches = [k for k in outer.routes if k[0] == self.command and self.path.startswith(k[1])]
                answer = outer.routes[max(matches, key=lambda k: len(k[1]))](req) if matches else (404, {}, {})
                if answer is None:
                    self.close_connection = True
                    self.connection.close()
                    return
                status, headers, payload = answer
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                for k, v in {"Content-Length": str(len(data)), **headers}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = _serve

            def log_message(self, *args):
                pass

            def handle_one_request(self):
                try:
                    super().handle_one_request()
                except (ValueError, OSError):
                    self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def calls(self, method, prefix):
        return [r for r in self.requests if r["method"] == method and r["path"].startswith(prefix)]
