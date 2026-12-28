"""social-post: `open` hands a draft to the person, who posts or schedules it on the site."""

import subprocess
import sys

import pytest
from social_post_fakes import png
from test_social_post_cli import world  # noqa: F401  (fixture)
from test_social_post_send import li_site, x_site  # noqa: F401  (fixtures)

from socialpost import cli, handoff
from socialpost.common import Refused


@pytest.fixture
def mac(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(cli, "is_terminal", lambda: False)  # an agent may run it
    calls = []
    world.env.mac = lambda args, text=None: calls.append((args, text))
    world.calls = calls
    return world


def new(world, *argv):  # noqa: F811
    assert world.run("draft", *argv) == 0, world.out
    return next(world.env.posts.iterdir()).name


def copied(world):  # noqa: F811
    return [text for args, text in world.calls if args == ["/usr/bin/pbcopy"]]


def test_it_copies_the_text_shows_the_picture_and_opens_the_site(mac):
    draft_id = new(mac, "--linkedin", "Héllo 🧬", "--image", str(png(mac.tmp / "a.png")), "--alt", "A square")
    assert mac.run("open", draft_id) == 0
    assert copied(mac) == ["Héllo 🧬"]
    picture = str(mac.env.posts / draft_id / "media-0.png")
    assert mac.calls[1:] == [(["/usr/bin/open", "-R", picture], None), (["/usr/bin/open", handoff.COMPOSE["linkedin"]], None)]
    assert "A square" in mac.out
    assert not mac.li.requests and mac.vault.reads == []


def test_a_draft_for_two_sites_needs_only(mac):
    draft_id = new(mac, "--x", "On X", "--linkedin", "On LinkedIn")
    assert mac.run("open", draft_id) == 1
    assert "--only" in mac.out and mac.calls == []
    assert mac.run("open", draft_id, "--only", "x") == 0
    assert copied(mac) == ["On X"] and mac.calls[-1][0][-1] == handoff.COMPOSE["x"]


def test_a_site_without_text_is_refused(mac):
    assert mac.run("open", new(mac, "--x", "On X"), "--only", "linkedin") == 1
    assert "no text for LinkedIn" in mac.out and mac.calls == []


def test_the_linkedin_link_is_in_the_copied_text(mac):
    draft_id = new(mac, "--linkedin", "Look", "--link", "https://a.co/b", "--link-title", "T")
    assert mac.run("open", draft_id) == 0
    assert copied(mac) == ["Look\n\nhttps://a.co/b"]


def test_a_link_that_makes_the_linkedin_text_too_long_is_refused(mac):
    draft_id = new(mac, "--linkedin", "a" * 2995, "--link", "https://a.co/b", "--link-title", "T")
    assert mac.run("open", draft_id) == 1
    assert "3000" in mac.out and mac.calls == []


def test_the_ai_label_is_named_because_the_site_does_not_get_it(mac):
    draft_id = new(mac, "--x", "On X", "--ai-media", "--image", str(png(mac.tmp / "a.png")), "--alt", "A square")
    assert mac.run("open", draft_id) == 0
    assert "made with AI" in mac.out


def test_changed_media_is_refused(mac):
    draft_id = new(mac, "--x", "On X", "--image", str(png(mac.tmp / "a.png")), "--alt", "A square")
    (mac.env.posts / draft_id / "media-0.png").write_bytes(b"other")
    assert mac.run("open", draft_id) == 1
    assert "changed" in mac.out and mac.calls == []


def test_an_opened_post_is_never_sent_until_the_owner_says_it_is_not_there(mac, monkeypatch):
    draft_id = new(mac, "--x", "On X", "--linkedin", "On LinkedIn")
    assert mac.run("open", draft_id, "--only", "linkedin") == 0
    assert mac.run("list") == 0 and "LinkedIn opened" in mac.out
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    assert mac.run("send", draft_id) == 1
    assert mac.x.calls("POST", "/2/tweets") and not mac.li.requests
    assert "by hand" in mac.out and f"resolve {draft_id} linkedin --not-posted" in mac.out
    assert mac.run("resolve", draft_id, "linkedin", "--not-posted") == 0
    assert mac.run("send", draft_id) == 0 and mac.li.calls("POST", "/rest/posts")


def test_a_post_opened_while_send_waits_for_the_tap_is_not_sent(mac, monkeypatch):
    draft_id = new(mac, "--x", "On X")
    monkeypatch.setattr(cli, "is_terminal", lambda: True)
    read = mac.vault.get
    monkeypatch.setattr(mac.vault, "get", lambda *a: (mac.run("open", draft_id), read(*a))[1])
    assert mac.run("send", draft_id) == 1
    assert copied(mac) == ["On X"] and not mac.x.calls("POST", "/2/tweets")


@pytest.mark.parametrize("state, word", [({"state": "posted", "url": "https://x.com/a/status/1"}, "status/1"), ({"state": "unknown"}, "--not-posted")])
def test_a_post_that_is_or_may_be_there_is_not_opened(mac, state, word):
    draft_id = new(mac, "--x", "On X")
    cli.drafts.load(draft_id, root=mac.env.posts).save_site("x", **state)
    assert mac.run("open", draft_id) == 1
    assert word in mac.out and mac.calls == []


def test_a_failed_copy_leaves_the_draft_ready(mac):
    def fail(args, text=None):
        raise Refused("pbcopy failed")

    draft_id = new(mac, "--x", "On X")
    mac.env.mac = fail
    assert mac.run("open", draft_id) == 1 and "pbcopy failed" in mac.out
    assert mac.run("list") == 0 and "X ready" in mac.out


def test_opened_is_on_disk_before_the_text_can_be_pasted(mac):
    draft_id, seen = new(mac, "--x", "On X"), []
    mac.env.mac = lambda args, text=None: seen.append(cli.drafts.load(draft_id, root=mac.env.posts).state("x")["state"])
    assert mac.run("open", draft_id) == 0 and seen[0] == "opened"


def test_an_opened_post_is_handed_over_again_only_when_asked(mac):
    draft_id = new(mac, "--x", "On X")
    assert mac.run("open", draft_id) == 0
    assert mac.run("open", draft_id) == 1
    assert "--again" in mac.out and "scheduled" in mac.out and copied(mac) == ["On X"]
    assert mac.run("open", draft_id, "--again") == 0 and copied(mac) == ["On X", "On X"]


@pytest.mark.parametrize("broken", [["/usr/bin/open", "-R"], ["/usr/bin/open", "https://x.com/compose/post"]])
def test_a_finder_or_browser_failure_says_what_to_do_by_hand(mac, broken):
    def some(args, text=None):
        if args[:2] == broken:
            raise Refused("open failed")
        mac.calls.append((args, text))

    draft_id = new(mac, "--x", "On X", "--image", str(png(mac.tmp / "a.png")), "--alt", "A square")
    mac.env.mac = some
    assert mac.run("open", draft_id) == 0
    assert len(mac.calls) == 2 and "open failed" in mac.out
    assert handoff.COMPOSE["x"] in mac.out and "media-0.png" in mac.out and "opened" in mac.out


def test_a_scheduled_post_is_not_to_be_resolved_as_not_posted(mac):
    draft_id = new(mac, "--x", "On X")
    assert mac.run("open", draft_id) == 0
    assert "neither posted nor scheduled" in mac.out


def test_the_draft_command_says_when_a_text_is_too_long_to_open(mac):
    draft_id = new(mac, "--linkedin", "a" * 2995, "--link", "https://a.co/b", "--link-title", "T")
    assert f"open {draft_id}" not in mac.out and "3000" in mac.out and f"send {draft_id}" in mac.out


def test_the_draft_command_says_how_to_open_it(mac):
    draft_id = new(mac, "--x", "On X")
    assert f"open {draft_id}" in mac.out


def test_a_program_that_fails_or_is_missing_is_a_refusal():
    for args in ([sys.executable, "-c", "raise SystemExit(3)"], ["/nonexistent/program"]):
        with pytest.raises(Refused, match="failed"):
            handoff.run_mac(args)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS clipboard")
def test_text_is_handed_over_as_utf8_whatever_the_locale(monkeypatch, tmp_path):
    monkeypatch.setenv("LC_ALL", "C")
    out = tmp_path / "out"
    handoff.run_mac([sys.executable, "-c", f"import os,sys; open({str(out)!r},'wb').write(os.environ['LC_ALL'].encode()+b'|'+sys.stdin.buffer.read())"], "é🧬")
    assert out.read_bytes() == b"en_US.UTF-8|" + "é🧬".encode()
    assert subprocess.run(["/usr/bin/which", "pbcopy"], capture_output=True).returncode == 0
