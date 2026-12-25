"""Signing in to each site, and renewing X's two-hour token."""

import base64
import hashlib
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from . import linkedin_api, x_api
from .common import Refused
from .http import NoAnswer, Rejected, parsed, request

PORT = 8723
PATH = "/callback"
WAIT = 300
SCOPES = "tweet.read tweet.write users.read media offline.access"
AUTHORIZE = "https://x.com/i/oauth2/authorize"
RENEW_BEFORE = 45 * 60  # a long video must not outlive the token
LINKEDIN_DAYS = 60


def _token(base, form, what):
    body = request("POST", f"{base}/2/oauth2/token", base=base, what=what, data=urlencode(form).encode(),
                   headers={"Content-Type": "application/x-www-form-urlencoded"},
                   hidden=[form[k] for k in ("refresh_token", "code", "code_verifier") if k in form])[1]
    return {"client_id": form["client_id"], "access": parsed(body, what, "access_token"), "refresh": parsed(body, what).get("refresh_token") or form.get("refresh_token"),
            "expires": time.time() + int(parsed(body, what, "expires_in"))}


class _Callback(BaseHTTPRequestHandler):
    timeout = 30

    def do_GET(self):
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        good = url.path == PATH and secrets.compare_digest(query.get("state", "").encode(), self.server.state.encode())
        text = b"Done. Go back to the terminal." if good else b"This is not the sign-in that is waiting."
        self.send_response(200 if good else 400)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)
        if good:
            self.server.answer = query

    def log_message(self, *args):
        pass  # the address holds the sign-in code


def x(client_id, base=x_api.BASE, browser=None, port=PORT, wait=WAIT):
    """Opens X's own page in the browser and waits on this Mac for the answer."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), _Callback)
    except OSError as err:
        raise Refused(f"port {port} on this Mac is in use, and X answers only there") from err
    with server:
        server.state, server.answer = secrets.token_urlsafe(24), None
        back = f"http://127.0.0.1:{server.server_port}{PATH}"
        browser(f"{AUTHORIZE}?" + urlencode({"response_type": "code", "client_id": client_id, "redirect_uri": back, "scope": SCOPES,
                                             "state": server.state, "code_challenge": challenge, "code_challenge_method": "S256"}))
        # Each connection has its own thread, so one that a browser opens and leaves idle blocks nothing.
        end, server.timeout = time.monotonic() + wait, 0.2
        while server.answer is None and time.monotonic() < end:
            server.handle_request()
        answer = server.answer
    if answer is None:
        raise Refused("nobody signed in within 5 minutes")
    if "code" not in answer:
        raise Refused("the sign-in was not allowed on X's page")
    return _token(base, {"grant_type": "authorization_code", "code": answer["code"], "redirect_uri": back, "code_verifier": verifier, "client_id": client_id}, "X sign-in")


def renew_x(login, base, store):
    """X's refresh token works once, so the new one is stored before anything uses it."""
    if login["expires"] - time.time() > RENEW_BEFORE:
        return login
    try:
        fresh = _token(base, {"grant_type": "refresh_token", "refresh_token": login["refresh"], "client_id": login["client_id"]}, "X sign-in renewal")
    except (NoAnswer, Rejected) as err:
        raise Refused(f"{err}. Sign in again: signin x") from err
    try:
        store(fresh)
    except Refused as err:
        raise Refused(f"the renewed sign-in could not be stored ({err}), and the old one is used up. Sign in again: signin x") from err
    return fresh


def linkedin(token, base=linkedin_api.BASE):
    """Checks a token made in LinkedIn's developer portal. LinkedIn does not say when it ends, so 60 days are counted from now."""
    token = token.strip()
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise Refused("that is not a token")
    who = linkedin_api.LinkedIn(token, base=base).me()
    return {"access": token, "expires": time.time() + LINKEDIN_DAYS * 86400}, who
