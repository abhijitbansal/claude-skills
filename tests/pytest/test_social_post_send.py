"""social-post: the two sites' calls and the rules for sending, against local stand-ins."""

import json
import time
import urllib.parse

import pytest
from social_post_fakes import FakeSite, mp4, png

from socialpost import drafts, send
from socialpost.common import Refused
from socialpost.http import NoAnswer, Rejected
from socialpost.linkedin_api import LinkedIn
from socialpost.x_api import X

TOKEN = "TOKEN-SECRET-1"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


@pytest.fixture
def x_site():
    site = FakeSite()
    site.posts = []

    def create(req):
        body = json.loads(req["body"])
        site.posts.insert(0, {"id": str(100 + len(site.posts)), "text": body["text"], "created_at": now()})
        return 201, {}, {"data": site.posts[0]}

    site.create = create
    site.routes = {
        ("GET", "/2/users/me"): lambda r: (200, {}, {"data": {"id": "7", "username": "someone"}}),
        ("GET", "/2/users/7/tweets"): lambda r: (200, {}, {"data": site.posts}),
        ("POST", "/2/media/upload/initialize"): lambda r: (200, {}, {"data": {"id": "55"}}),
        ("POST", "/2/media/upload/55/append"): lambda r: (204, {}, b""),
        ("POST", "/2/media/upload/55/finalize"): lambda r: (200, {}, {"data": {"id": "55"}}),
        ("POST", "/2/media/metadata"): lambda r: (200, {}, {"data": {}}),
        ("POST", "/2/tweets"): create,
        ("DELETE", "/2/tweets/"): lambda r: (200, {}, {"data": {"deleted": True}}),
    }
    yield site
    site.close()


@pytest.fixture
def li_site():
    site = FakeSite()
    site.routes = {
        ("GET", "/v2/userinfo"): lambda r: (200, {}, {"sub": "abC1", "name": "Some One"}),
        ("POST", "/rest/images?action=initializeUpload"): lambda r: (200, {}, {"value": {"uploadUrl": f"{site.base}/up/img", "image": "urn:li:image:I1"}}),
        ("PUT", "/up/"): lambda r: (201, {"ETag": f'"e{len(site.calls("PUT", "/up/"))}"'}, b""),
        ("POST", "/rest/videos?action=initializeUpload"): lambda r: (200, {}, {"value": {
            "video": "urn:li:video:V1", "uploadToken": "", "uploadInstructions": [
                {"uploadUrl": f"{site.base}/up/1", "firstByte": 0, "lastByte": 59_999}, {"uploadUrl": f"{site.base}/up/2", "firstByte": 60_000, "lastByte": 99_999}]}}),
        ("POST", "/rest/videos?action=finalizeUpload"): lambda r: (200, {}, b""),
        ("GET", "/rest/videos/"): lambda r: (200, {}, {"status": "AVAILABLE"}),
        ("POST", "/rest/posts"): lambda r: (201, {"x-restli-id": "urn:li:share:9"}, b""),
        ("DELETE", "/rest/posts/"): lambda r: (204, {}, b""),
    }
    yield site
    site.close()


def clients(x_site, li_site):
    slept = []
    return {"x": X(TOKEN, base=x_site.base, sleep=slept.append), "linkedin": LinkedIn(TOKEN, base=li_site.base, sleep=slept.append)}


def draft(tmp_path, **kw):
    return drafts.create(**{"x": "On X", "linkedin": "On LinkedIn (now)", "root": tmp_path, **kw})


def reload(d, tmp_path):
    return drafts.load(d.id, root=tmp_path)


def test_both_sites_get_their_own_text_once(tmp_path, x_site, li_site):
    d = draft(tmp_path)
    c = clients(x_site, li_site)
    result = send.send(d, c)
    assert [r["state"] for r in result.values()] == ["posted", "posted"]
    assert result["x"]["url"] == "https://x.com/someone/status/100"
    assert result["linkedin"]["url"] == "https://www.linkedin.com/feed/update/urn:li:share:9"
    body = json.loads(li_site.calls("POST", "/rest/posts")[0]["body"])
    assert body["author"] == "urn:li:person:abC1"
    assert body["commentary"] == "On LinkedIn \\(now\\)"
    assert (body["visibility"], body["lifecycleState"], body["distribution"]["feedDistribution"]) == ("PUBLIC", "PUBLISHED", "MAIN_FEED")
    sent = li_site.calls("POST", "/rest/posts")[0]["headers"]
    assert sent["linkedin-version"].isdigit() and sent["x-restli-protocol-version"] == "2.0.0"
    again = send.send(reload(d, tmp_path), c)
    assert again == result
    assert len(x_site.calls("POST", "/2/tweets")) == len(li_site.calls("POST", "/rest/posts")) == 1


def test_images_with_alt_text_on_both(tmp_path, x_site, li_site):
    img = png(tmp_path / "a.png")
    d = draft(tmp_path / "s", images=[(img, "A square"), (img, "Another")], ai_media=True)
    send.send(d, clients(x_site, li_site))
    post = json.loads(x_site.calls("POST", "/2/tweets")[0]["body"])
    assert post["media"] == {"media_ids": ["55", "55"]} and post["made_with_ai"] is True
    assert json.loads(x_site.calls("POST", "/2/media/metadata")[0]["body"]) == {"id": "55", "metadata": {"alt_text": {"text": "A square"}}}
    append = x_site.calls("POST", "/2/media/upload/55/append")[0]
    assert img.read_bytes() in append["body"] and b'name="segment_index"' in append["body"]
    content = json.loads(li_site.calls("POST", "/rest/posts")[0]["body"])["content"]
    assert content == {"multiImage": {"images": [{"id": "urn:li:image:I1", "altText": "A square"}, {"id": "urn:li:image:I1", "altText": "Another"}]}}
    assert li_site.calls("PUT", "/up/img")[0]["body"] == img.read_bytes()


def test_a_video_goes_up_in_parts_and_waits_for_processing(tmp_path, x_site, li_site):
    states = iter([{"state": "in_progress", "check_after_secs": 5}, {"state": "succeeded"}])
    x_site.routes["POST", "/2/media/upload/55/finalize"] = lambda r: (200, {}, {"data": {"id": "55", "processing_info": {"state": "pending", "check_after_secs": 1}}})
    x_site.routes["GET", "/2/media/upload?"] = lambda r: (200, {}, {"data": {"processing_info": next(states)}})
    li_states = iter(["PROCESSING", "AVAILABLE"])
    li_site.routes["GET", "/rest/videos/"] = lambda r: (200, {}, {"status": next(li_states)})
    clip = mp4(tmp_path / "v.mp4")
    d = draft(tmp_path / "s", video=clip)
    assert [r["state"] for r in send.send(d, clients(x_site, li_site)).values()] == ["posted", "posted"]
    assert b"".join(r["body"] for r in li_site.calls("PUT", "/up/")) == clip.read_bytes()
    done = json.loads(li_site.calls("POST", "/rest/videos?action=finalizeUpload")[0]["body"])["finalizeUploadRequest"]
    assert done == {"video": "urn:li:video:V1", "uploadToken": "", "uploadedPartIds": ["e1", "e2"]}


def test_linkedin_video_status_may_be_forbidden(tmp_path, x_site, li_site):
    li_site.routes["GET", "/rest/videos/"] = lambda r: (403, {}, {"message": "no"})
    d = draft(tmp_path / "s", x=None, video=mp4(tmp_path / "v.mp4"))
    assert send.send(d, clients(x_site, li_site))["linkedin"]["state"] == "posted"


def test_a_failed_video_is_not_posted(tmp_path, x_site, li_site):
    li_site.routes["GET", "/rest/videos/"] = lambda r: (200, {}, {"status": "PROCESSING_FAILED", "processingFailureReason": "codec"})
    d = draft(tmp_path / "s", x=None, video=mp4(tmp_path / "v.mp4"))
    result = send.send(d, clients(x_site, li_site))["linkedin"]
    assert result["state"] == "ready" and "codec" in result["error"]
    assert not li_site.calls("POST", "/rest/posts")


def test_the_link_card(tmp_path, x_site, li_site):
    d = draft(tmp_path, link="https://youtu.be/a_b", link_title="The film")
    send.send(d, clients(x_site, li_site))
    assert json.loads(li_site.calls("POST", "/rest/posts")[0]["body"])["content"] == {"article": {"source": "https://youtu.be/a_b", "title": "The film"}}


def test_one_site_failing_leaves_the_other_and_a_rerun_sends_only_what_is_missing(tmp_path, x_site, li_site):
    x_site.routes["POST", "/2/tweets"] = lambda r: (403, {}, {"detail": "You are not allowed to create a Tweet with duplicate content."})
    d = draft(tmp_path)
    result = send.send(d, clients(x_site, li_site))
    assert result["x"]["state"] == "ready" and "duplicate content" in result["x"]["error"]
    assert result["linkedin"]["state"] == "posted"
    x_site.routes["POST", "/2/tweets"] = x_site.create
    again = send.send(reload(d, tmp_path), clients(x_site, li_site))
    assert again["x"]["state"] == "posted" and "error" not in again["x"]
    assert len(li_site.calls("POST", "/rest/posts")) == 1


@pytest.mark.parametrize("answer", [lambda r: None, lambda r: (500, {}, {}), lambda r: (503, {}, {}), lambda r: (201, {}, b"not json")])
def test_x_a_lost_answer_is_looked_up_never_sent_again(tmp_path, x_site, li_site, answer):
    def posted_but_lost(req):
        x_site.create(req)
        return answer(req)

    x_site.routes["POST", "/2/tweets"] = posted_but_lost
    result = send.send(draft(tmp_path, linkedin=None), clients(x_site, li_site))["x"]
    assert (result["state"], result["url"]) == ("posted", "https://x.com/someone/status/100")
    assert len(x_site.calls("POST", "/2/tweets")) == 1


def test_x_the_lookup_reads_through_shortened_links(tmp_path, x_site, li_site):
    def lost(req):
        x_site.posts.insert(0, {"id": "9", "created_at": now(), "text": "On X &amp; on\n\nhttps://t.co/zz", "entities": {"urls": [{"url": "https://t.co/zz", "expanded_url": "https://youtu.be/a"}]}})
        return None

    x_site.routes["POST", "/2/tweets"] = lost
    d = draft(tmp_path, x="On X & on", linkedin=None, link="https://youtu.be/a")
    assert send.send(d, clients(x_site, li_site))["x"]["id"] == "9"


def test_an_answer_that_stays_unknown_blocks_every_rerun_until_resolved(tmp_path, x_site, li_site):
    x_site.routes["POST", "/2/tweets"] = li_site.routes["POST", "/rest/posts"] = lambda r: None
    d = draft(tmp_path)
    result = send.send(d, clients(x_site, li_site))
    assert [r["state"] for r in result.values()] == ["unknown", "unknown"]
    x_site.routes["POST", "/2/tweets"] = x_site.create
    send.send(reload(d, tmp_path), clients(x_site, li_site))
    assert len(x_site.calls("POST", "/2/tweets")) == len(li_site.calls("POST", "/rest/posts")) == 1

    send.resolve(reload(d, tmp_path), "linkedin", posted="https://www.linkedin.com/feed/update/urn:li:share:5")
    send.resolve(reload(d, tmp_path), "x", posted=None)
    final = send.send(reload(d, tmp_path), clients(x_site, li_site))
    assert final["linkedin"]["url"].endswith("share:5")
    assert final["x"]["state"] == "posted"
    assert len(li_site.calls("POST", "/rest/posts")) == 1
    with pytest.raises(Refused, match="nothing to resolve"):
        send.resolve(reload(d, tmp_path), "x", posted=None)


def test_a_crash_during_the_create_call_counts_as_unknown(tmp_path, x_site, li_site):
    d = draft(tmp_path, x=None)
    c = clients(x_site, li_site)

    def crash(*a, **k):
        assert reload(d, tmp_path).state("linkedin")["state"] == "unknown"  # on disk before the call
        raise KeyboardInterrupt

    c["linkedin"].create = crash
    with pytest.raises(KeyboardInterrupt):
        send.send(d, c)
    assert send.send(reload(d, tmp_path), clients(x_site, li_site))["linkedin"]["state"] == "unknown"
    assert not li_site.calls("POST", "/rest/posts")


def test_a_failed_upload_posts_nothing_and_can_be_sent_again(tmp_path, x_site, li_site):
    x_site.routes["POST", "/2/media/upload/55/append"] = lambda r: (500, {}, {})
    d = draft(tmp_path / "s", linkedin=None, images=[(png(tmp_path / "a.png"), "A")])
    assert send.send(d, clients(x_site, li_site))["x"]["state"] == "ready"
    assert not x_site.calls("POST", "/2/tweets")


def test_media_swapped_after_the_preview_is_not_posted(tmp_path, x_site, li_site):
    d = draft(tmp_path / "s", images=[(png(tmp_path / "a.png"), "A")])
    d.media[0].path.write_bytes(png(tmp_path / "b.png", size=50).read_bytes())
    result = send.send(d, clients(x_site, li_site))
    assert all("changed" in r["error"] for r in result.values())
    assert not x_site.requests or not x_site.calls("POST", "/2/tweets")


def test_a_token_never_leaves_its_site_or_shows_in_an_error(tmp_path, x_site, li_site):
    elsewhere = FakeSite()
    try:
        li_site.routes["POST", "/rest/images?action=initializeUpload"] = lambda r: (200, {}, {"value": {"uploadUrl": f"{elsewhere.base}/up", "image": "urn:li:image:I1"}})
        x_site.routes["POST", "/2/tweets"] = lambda r: (302, {"Location": f"{elsewhere.base}/x"}, b"")
        d = draft(tmp_path / "s", images=[(png(tmp_path / "a.png"), "A")])
        result = send.send(d, clients(x_site, li_site))
        assert elsewhere.requests == []
        assert TOKEN not in json.dumps(result)
    finally:
        elsewhere.close()
    x_site.routes["GET", "/2/users/me"] = lambda r: (401, {}, {"detail": f"bad token {TOKEN}\n\x1b[31mline two"})
    with pytest.raises(Rejected) as err:
        X(TOKEN, base=x_site.base).me()
    assert TOKEN not in str(err.value) and "\x1b" not in str(err.value) and "401" in str(err.value)


def test_delete(x_site, li_site, tmp_path):
    c = clients(x_site, li_site)
    c["x"].delete("100")
    c["linkedin"].delete("urn:li:share:9")
    assert x_site.calls("DELETE", "/2/tweets/100")
    assert urllib.parse.unquote(li_site.calls("DELETE", "/rest/posts/")[0]["path"]) == "/rest/posts/urn:li:share:9"
    x_site.routes["DELETE", "/2/tweets/"] = lambda r: (200, {}, {"data": {"deleted": False}})
    with pytest.raises(NoAnswer):
        c["x"].delete("100")


def test_a_second_run_that_loaded_the_draft_early_does_not_post_again(tmp_path, x_site, li_site):
    first = draft(tmp_path)
    second = reload(first, tmp_path)
    send.send(first, clients(x_site, li_site))
    assert send.send(second, clients(x_site, li_site))["x"]["state"] == "posted"
    assert len(x_site.calls("POST", "/2/tweets")) == len(li_site.calls("POST", "/rest/posts")) == 1


def test_a_draft_edited_after_it_was_shown_is_not_sent(tmp_path, x_site, li_site):
    shown = draft(tmp_path)
    path = shown.dir / "post.json"
    path.write_text(path.read_text().replace("On X", "Not what was shown"))
    with pytest.raises(Refused, match="changed"):
        send.send(shown, clients(x_site, li_site))
    assert not x_site.requests and not li_site.requests


def test_an_older_post_with_the_same_text_is_not_taken_for_this_one(tmp_path, x_site, li_site):
    x_site.posts.insert(0, {"id": "3", "text": "On X", "created_at": "2026-01-02T03:04:05.000Z"})
    x_site.routes["POST", "/2/tweets"] = lambda r: (503, {}, {})
    assert send.send(draft(tmp_path, linkedin=None), clients(x_site, li_site))["x"]["state"] == "unknown"


@pytest.mark.parametrize("path, answer", [
    ("/2/users/me", (200, {}, {"data": None})),
    ("/2/users/me", (500, {"Content-Length": "999"}, b"{")),
    ("/2/media/upload/55/finalize", (200, {}, {"data": {"processing_info": {"state": "pending", "check_after_secs": "soon"}}})),
    ("/2/tweets", (200, {}, {"data": ["odd"]})),
])
def test_an_odd_answer_from_one_site_never_stops_the_other(tmp_path, x_site, li_site, path, answer):
    for method in ("GET", "POST"):
        if (method, path) in x_site.routes:
            x_site.routes[method, path] = lambda r: answer
    d = draft(tmp_path / "s", images=[(png(tmp_path / "a.png"), "A")])
    result = send.send(d, clients(x_site, li_site))
    assert result["linkedin"]["state"] == "posted"
    assert result["x"]["state"] == ("unknown" if path == "/2/tweets" else "ready") and result["x"]["error"]


def test_a_reason_from_linkedin_cannot_steer_the_terminal(tmp_path, x_site, li_site):
    li_site.routes["GET", "/rest/videos/"] = lambda r: (200, {}, {"status": "PROCESSING_FAILED", "processingFailureReason": "a\x1b[2Jb"})
    d = draft(tmp_path / "s", x=None, video=mp4(tmp_path / "v.mp4"))
    assert "\x1b" not in send.send(d, clients(x_site, li_site))["linkedin"]["error"]


def test_resolving_clears_the_old_warning(tmp_path, x_site, li_site):
    li_site.routes["POST", "/rest/posts"] = lambda r: None
    d = draft(tmp_path, x=None)
    send.send(d, clients(x_site, li_site))
    send.resolve(d, "linkedin", posted=None)
    assert "error" not in reload(d, tmp_path).state("linkedin")
