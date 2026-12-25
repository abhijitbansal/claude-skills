"""One HTTP call. It keeps a token on its own site and tells a definite no from an answer that never came."""

import http.client
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .common import Refused, first_line

TIMEOUT = 60


class Rejected(Exception):
    """The site said no, so nothing was created."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


class NoAnswer(Exception):
    """No clear answer: whatever was asked for may have happened."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # a redirect could carry the token to another site


_opener = urllib.request.build_opener(_NoRedirect)


def on_site(url, base):
    """Whether `url` is on the site of `base`: the same origin, or for a real site an https host below the same domain."""
    a, b = urlsplit(url), urlsplit(base)
    if (a.scheme, a.netloc) == (b.scheme, b.netloc):
        return True
    domain = ".".join((b.hostname or "").split(".")[-2:])
    return b.scheme == "https" == a.scheme and (a.hostname or "").endswith("." + domain) and a.port in (None, 443)


def _reason(body, hidden):
    try:
        data = json.loads(body)
        text = next((data[k] for k in ("detail", "message", "error_description", "error", "title") if isinstance(data.get(k), str)), "")
    except (ValueError, AttributeError):
        text = ""
    for secret in hidden:
        text = text.replace(secret, "[hidden]")
    return first_line(text)


def request(method, url, *, base, what, token=None, headers=None, data=None, as_json=None, hidden=()):
    """Returns (headers, body). `what` names the step in an error; the token and the values in `hidden` are never in one."""
    if not on_site(url, base):
        raise Rejected(f"{what}: the site named an address that is not its own; nothing was sent there", 0)
    head = dict(headers or {})
    if as_json is not None:
        data, head["Content-Type"] = json.dumps(as_json).encode(), "application/json"
    if token:
        head["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=head)
    try:
        with _opener.open(req, timeout=TIMEOUT) as res:
            return res.headers, res.read()
    except urllib.error.HTTPError as err:
        with err:
            try:
                body = err.read(100_000)
            except (OSError, http.client.HTTPException):
                body = b""  # the status alone decides; the reason is only for the person
            reason = _reason(body, [s for s in (token, *hidden) if s])
        message = f"{what} failed (HTTP {err.code})" + (f": {reason}" if reason else "")
        if 400 <= err.code < 500 and err.code != 408:
            raise Rejected(message, err.code) from None
        raise NoAnswer(message) from None
    except (OSError, http.client.HTTPException):
        raise NoAnswer(f"{what}: no answer from the site") from None


def parsed(body, what, *path):
    """The value at `path` in a JSON answer."""
    try:
        value = json.loads(body)
        for key in path:
            value = value[key]
        return value
    except (ValueError, KeyError, TypeError, IndexError):
        raise NoAnswer(f"{what}: the site's answer could not be read") from None


def told(err):
    """What to tell the person about any failure of a site's step. An unforeseen one is named only by its type."""
    return str(err) if isinstance(err, (NoAnswer, Rejected, Refused)) else f"the site gave an answer this tool does not understand ({type(err).__name__})"
