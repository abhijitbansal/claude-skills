"""social-post: sign-in, token renewal, live tests, the command and the Touch ID helper."""

import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest
from social_post_fakes import SKILL, png
from test_social_post_send import TOKEN, li_site, x_site  # noqa: F401  (fixtures)

from socialpost import cli, drafts, signin, x_api
from socialpost.common import Refused
from socialpost.vault import Vault


class FakeVault:
    def __init__(self, **boxes):
        self.boxes, self.reads, self.refuse = boxes, [], False

    def get(self, names, reason):
        self.reads.append((tuple(names), reason))
        if self.refuse:
            raise Refused("Touch ID was not given")
        return [dict(self.boxes[n]) for n in names]

    def put(self, name, value):
        self.boxes[name] = dict(value)

    def has(self, name):
        return name in self.boxes

    def delete(self, name):
        del self.boxes[name]


@pytest.fixture
def world(tmp_path, x_site, li_site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    vault = FakeVault(**{"x-login": {"client_id": "cid", "access": TOKEN, "refresh": "R1", "expires": time.time() + 7000},
                         "linkedin-login": {"access": TOKEN, "expires": time.time() + 50 * 86400}})
    env = cli.Env(home=tmp_path / "home", vault=vault, x_base=x_site.base, linkedin_base=li_site.base, sleep=lambda s: None)

    class World:
        pass

    w = World()
    w.vault, w.env, w.x, w.li, w.tmp = vault, env, x_site, li_site, tmp_path

    def run(*argv):
        out = io.StringIO()
        code = cli.main(list(argv), env=env, out=out)
        w.out = out.getvalue()
        assert TOKEN not in w.out and "R1" not in w.out and "R2" not in w.out
        return code

    w.run = run
    w.draft = lambda *extra: (run("draft", "--x", "On X", "--linkedin", "On LinkedIn", *extra), re.search(r"\d{8}-[0-9a-f]{6}", w.out).group(0))[1]
    return w


def test_draft_then_send(world):
    draft_id = world.draft("--image", str(png(world.tmp / "a.png")), "--alt", "A square")
    assert world.vault.reads == [] and not world.x.requests and not world.li.requests
    assert world.run("send", draft_id) == 0
    assert "https://x.com/someone/status/100" in world.out and "urn:li:share:9" in world.out
    assert world.out.index("On LinkedIn") < world.out.index("https://x.com")
    assert world.vault.reads == [(("x-login", "linkedin-login"), f"send:{draft_id}")]
    assert world.run("send", draft_id) == 0  # all done: links again, no tap
    assert len(world.vault.reads) == 1


def test_no_tap_no_post(world):
    draft_id = world.draft()
    world.vault.refuse = True
    assert world.run("send", draft_id) == 1
    assert not world.x.requests and not world.li.requests


@pytest.mark.parametrize("argv", [["send", "20261225-abcdef"], ["check"], ["test"], ["signin", "x"], ["signout", "x"], ["setup"], ["resolve", "20261225-abcdef", "x", "--not-posted"]])
def test_owner_commands_need_a_terminal(world, monkeypatch, argv):
    monkeypatch.setattr(cli, "is_terminal", lambda: False)
    assert world.run(*argv) == 1
    assert "terminal" in world.out and world.vault.reads == []


def test_only_one_site(world):
    draft_id = world.draft()
    assert world.run("send", draft_id, "--only", "x") == 0
    assert not world.li.requests and world.vault.reads[0][0] == ("x-login",)
    assert "On LinkedIn" not in world.out


def test_a_missing_or_expired_login_is_said_before_the_tap(world):
    draft_id = world.draft()
    del world.vault.boxes["linkedin-login"]
    assert world.run("send", draft_id) == 1
    assert "signin linkedin" in world.out and world.vault.reads == []
    world.vault.boxes["linkedin-login"] = {"access": TOKEN, "expires": time.time() - 5}
    assert world.run("send", draft_id) == 1
    assert "signin linkedin" in world.out and world.x.calls("POST", "/2/tweets") and not world.li.requests


def test_an_unknown_post_tells_the_owner_what_to_do(world):
    world.li.routes["POST", "/rest/posts"] = lambda r: None
    draft_id = world.draft()
    assert world.run("send", draft_id) == 1
    assert f"resolve {draft_id} linkedin" in world.out
    reads = len(world.vault.reads)
    assert world.run("send", draft_id) == 1  # nothing to send, so no tap
    assert len(world.vault.reads) == reads
    assert world.run("resolve", draft_id, "linkedin", "--posted", "https://evil.example/x") == 1
    assert world.run("resolve", draft_id, "linkedin", "--posted", "https://www.linkedin.com/feed/update/urn:li:share:4") == 0
    assert world.run("send", draft_id) == 0


def test_a_renewed_x_token_is_stored_before_it_is_used(world):
    world.vault.boxes["x-login"].update(access="OLD", expires=time.time() + 60)
    stored = []

    def renew(req):
        form = dict(urllib.parse.parse_qsl(req["body"].decode()))
        assert form == {"grant_type": "refresh_token", "refresh_token": "R1", "client_id": "cid"}
        return 200, {}, {"access_token": TOKEN, "refresh_token": "R2", "expires_in": 7200}

    me = world.x.routes["GET", "/2/users/me"]
    world.x.routes["POST", "/2/oauth2/token"] = renew
    world.x.routes["GET", "/2/users/me"] = lambda r: (stored.append(world.vault.boxes["x-login"]["refresh"]), me(r))[1]
    assert world.run("send", world.draft()) == 0
    assert stored[0] == "R2" and world.x.calls("POST", "/2/tweets")[0]["headers"]["authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize("answer", [lambda r: (400, {}, {"error": "invalid_request"}), lambda r: None])
def test_a_failed_renewal_asks_for_a_new_sign_in_and_linkedin_still_goes(world, answer):
    world.vault.boxes["x-login"]["expires"] = 0
    world.x.routes["POST", "/2/oauth2/token"] = answer
    assert world.run("send", world.draft()) == 1
    assert "signin x" in world.out and "urn:li:share:9" in world.out


def test_check_uploads_but_never_posts(world):
    assert world.run("check") == 0
    assert "someone" in world.out and "Some One" in world.out
    assert world.x.calls("POST", "/2/media/upload/55/finalize") and world.li.calls("PUT", "/up/")
    assert not world.x.calls("POST", "/2/tweets") and not world.li.calls("POST", "/rest/posts")


def test_test_posts_then_deletes(world):
    assert world.run("test") == 0
    assert json.loads(world.li.calls("POST", "/rest/posts")[0]["body"])["visibility"] == "CONNECTIONS"
    assert world.x.calls("DELETE", "/2/tweets/100") and world.li.calls("DELETE", "/rest/posts/")


def test_test_says_when_a_post_could_not_be_deleted(world):
    world.x.routes["DELETE", "/2/tweets/"] = lambda r: (500, {}, {})
    assert world.run("test") == 1
    assert "https://x.com/someone/status/100" in world.out and "by hand" in world.out
    assert world.li.calls("DELETE", "/rest/posts/")


def test_test_finds_and_deletes_a_post_whose_answer_was_lost(world):
    world.x.routes["POST", "/2/tweets"] = lambda r: (world.x.create(r), None)[1]
    world.run("test", "--only", "x")
    assert world.x.calls("DELETE", "/2/tweets/100")


def test_x_sign_in(world):
    seen = {}

    def exchange(req):
        form = dict(urllib.parse.parse_qsl(req["body"].decode()))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        assert challenge == seen["code_challenge"] and form["code"] == "CODE" and form["redirect_uri"] == seen["redirect_uri"]
        return 200, {}, {"access_token": TOKEN, "refresh_token": "R2", "expires_in": 7200}

    def browser(url):
        seen.update(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert seen["code_challenge_method"] == "S256" and seen["scope"].split() == ["tweet.read", "tweet.write", "users.read", "media", "offline.access"] and seen["redirect_uri"].startswith("http://127.0.0.1:")

        def visit():
            for query in ({"code": "EVIL", "state": "wrong"}, {"code": "CODE", "state": seen["state"]}):
                try:
                    urllib.request.urlopen(f"{seen['redirect_uri']}?{urllib.parse.urlencode(query)}").read()
                except urllib.error.HTTPError as err:
                    assert err.code == 400

        threading.Thread(target=visit, daemon=True).start()
        return True

    world.x.routes["POST", "/2/oauth2/token"] = exchange
    world.env.browser, world.env.port = browser, 0
    assert world.run("signin", "x", "--client-id", "cid2") == 0
    assert world.vault.boxes["x-login"]["client_id"] == "cid2" and world.vault.boxes["x-login"]["refresh"] == "R2"
    assert "someone" in world.out


def test_x_sign_in_refused_by_the_owner(world):
    def browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        threading.Thread(target=lambda: urllib.request.urlopen(f"{q['redirect_uri']}?error=access_denied&state={q['state']}").read(), daemon=True).start()

    with pytest.raises(Refused, match="not allowed"):
        signin.x("cid", base=world.x.base, browser=browser, port=0)


def test_linkedin_sign_in_checks_the_token_before_storing_it(world):
    world.env.ask_secret = lambda prompt: f" {TOKEN} "
    world.vault.boxes.clear()
    assert world.run("signin", "linkedin") == 0
    assert world.vault.boxes["linkedin-login"]["access"] == TOKEN
    world.vault.boxes.clear()
    world.li.routes["GET", "/v2/userinfo"] = lambda r: (401, {}, {"message": "bad"})
    assert world.run("signin", "linkedin") == 1
    assert world.vault.boxes == {}


def test_bad_arguments_are_refused(world):
    for argv in (["draft", "--x", "a", "--imag", "b"], ["post"], []):
        with pytest.raises(SystemExit) as err:
            world.run(*argv)
        assert err.value.code == 2
    assert world.run("draft", "--x", "a", "--image", "b.png") == 1 and "--alt" in world.out


def test_show_and_list(world):
    draft_id = world.draft()
    assert world.run("show", draft_id) == 0 and "On LinkedIn" in world.out
    assert world.run("list") == 0 and draft_id in world.out


def test_a_changed_or_missing_helper_is_refused(tmp_path):
    vault = Vault(tmp_path)
    with pytest.raises(Refused, match="setup"):
        vault.has("x-login")
    vault.bin.parent.mkdir()
    vault.bin.write_text("#!/bin/sh\nexit 0\n")
    vault.bin.chmod(0o700)
    vault.pin.write_text("0" * 64)
    with pytest.raises(Refused, match="changed"):
        vault.has("x-login")


@pytest.mark.skipif(sys.platform != "darwin" or not shutil.which("swiftc"), reason="needs macOS with swiftc")
def test_the_real_helper_never_gives_a_value_without_a_tap(tmp_path):
    vault = Vault(tmp_path / "home")
    try:
        vault.setup(SKILL / "vault")
    except Refused as err:
        if "Secure Enclave" in str(err):
            pytest.skip(str(err))
        raise
    assert vault.has("x-login") is False
    vault.put("x-login", {"access": TOKEN})
    assert vault.has("x-login") is True
    box = vault.dir / "x-login.box"
    assert TOKEN.encode() not in box.read_bytes() and box.stat().st_mode & 0o777 == 0o600
    res = subprocess.run([str(vault.bin), "--vault-dir", str(vault.dir), "get", "--no-ui", "x-login"], capture_output=True, text=True)
    assert (res.returncode, res.stdout) == (4, "")
    vault.setup(SKILL / "vault")  # again: keeps the key and the boxes
    assert vault.has("x-login") is True
    vault.delete("x-login")
    assert vault.has("x-login") is False


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS ships Python 3.9")
def test_it_starts_on_the_python_that_macos_ships():
    res = subprocess.run(["/usr/bin/python3", str(SKILL / "scripts/social_post.py"), "--help"], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_drafts_live_under_the_given_home(world):
    world.draft()
    assert list((world.tmp / "home/posts").iterdir()) and drafts.POSTS.parent.name == "social-post"


def test_the_test_text_is_shown_before_the_tap(world):
    world.vault.refuse = True
    assert world.run("test") == 1
    assert world.out.count("Testing a posting tool") == 2


def test_test_warns_when_neither_the_answer_nor_the_lookup_came(world):
    world.x.routes["POST", "/2/tweets"] = lambda r: (world.x.create(r), None)[1]
    world.x.routes["GET", "/2/users/7/tweets"] = lambda r: (429, {}, {})
    assert world.run("test") == 1
    assert "X: the test post may be up" in world.out and "by hand" in world.out
    assert world.li.calls("DELETE", "/rest/posts/")


def test_an_interrupted_test_warns_too(world, monkeypatch):
    def stop(self, *a):
        raise KeyboardInterrupt

    monkeypatch.setattr(x_api.X, "create", stop)
    assert world.run("test") == 1
    assert "X: the test post may be up" in world.out and "by hand" in world.out


def test_an_idle_connection_does_not_block_the_x_sign_in(world):
    import socket
    world.x.routes["POST", "/2/oauth2/token"] = lambda r: (200, {}, {"access_token": TOKEN, "refresh_token": "R2", "expires_in": 7200})

    def browser(url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        browser.idle = socket.create_connection(("127.0.0.1", urllib.parse.urlsplit(q["redirect_uri"]).port))
        time.sleep(0.05)
        threading.Thread(target=lambda: urllib.request.urlopen(f"{q['redirect_uri']}?code=C&state={q['state']}").read(), daemon=True).start()

    start = time.monotonic()
    assert signin.x("cid", base=world.x.base, browser=browser, port=0, wait=4)["refresh"] == "R2"
    assert time.monotonic() - start < 3
    browser.idle.close()


def test_a_refresh_token_echoed_by_x_is_not_printed(world):
    world.vault.boxes["x-login"]["expires"] = 0
    world.x.routes["POST", "/2/oauth2/token"] = lambda r: (400, {}, {"error_description": "Value R1 was invalid"})
    assert world.run("send", world.draft()) == 1  # `run` checks that R1 is not in the output


def test_a_renewed_token_that_cannot_be_stored_asks_for_a_new_sign_in(world):
    world.vault.boxes["x-login"]["expires"] = 0
    world.x.routes["POST", "/2/oauth2/token"] = lambda r: (200, {}, {"access_token": TOKEN, "refresh_token": "R2", "expires_in": 7200})

    def full(name, value):
        raise Refused("disk full")

    world.vault.put = full
    assert world.run("send", world.draft("--link", "https://a.co/b", "--link-title", "T"), "--only", "x") == 1
    assert "signin x" in world.out and not world.x.calls("POST", "/2/tweets")


def test_printed_commands_can_be_run_as_they_are(world):
    world.li.routes["POST", "/rest/posts"] = lambda r: None
    draft_id = world.draft()
    script = str(SKILL / "scripts/social_post.py")
    assert f"python3 {script} send {draft_id}" in world.out
    world.run("send", draft_id)
    assert f"python3 {script} resolve {draft_id} linkedin --not-posted" in world.out
