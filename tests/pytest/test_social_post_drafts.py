"""social-post: limits, escaping, drafts and the preview."""

import json
import stat

import pytest
from social_post_fakes import mp4, png

from socialpost import drafts, limits, media
from socialpost.common import Refused


@pytest.mark.parametrize("text, length", [
    ("hello", 5),
    ("a" * 280, 280),
    ("日本", 4),
    ("🎬", 2),
    ("see https://example.com/a/very/long/path?with=query", 4 + 23),
    ("see example.com now", 4 + 23 + 4),
    ("https://example.com.", 24),
    ("(https://example.com/a)", 25),
    ("https://example.com/" + "日" * 200, 23 + 400),
    ("some.very.long.dotted.name.that.is.not.a.link", 45),
])
def test_x_length_is_weighted(text, length):
    assert limits.x_length(text) == length


@pytest.mark.parametrize("text, expected", [
    ("read https://example.com", True), ("read example.com", True), ("v1.2 is out", False), ("e.g. this", False), ("done.Next", True),
    ("詳細はexample.com", True), ("münchen.de", True), ("пример.рф", True), ("3.14 and 2.5x", False),
])
def test_x_link_detection_errs_towards_the_higher_price(text, expected):
    assert limits.x_has_link(text) is expected


@pytest.mark.parametrize("text, escaped", [
    ("plain text.", "plain text."),
    ("a (b) [c] {d} <e> @f *g* h_i ~j | k\\l", "a \\(b\\) \\[c\\] \\{d\\} \\<e\\> \\@f \\*g\\* h\\_i \\~j \\| k\\\\l"),
    ("#video and C# and #a_b", "{hashtag|\\#|video} and C\\# and \\#a\\_b"),
])
def test_linkedin_reserved_characters_are_escaped(text, escaped):
    assert limits.linkedin_commentary(text) == escaped


@pytest.mark.parametrize("bad", ["a\x1b[2Kb", "a\rb", "a\u202eb", "a\u2066b", "a\x07", "a\u200bb", "", "a\ufe01b", "a\U000e0101b", "a\u034fb", "a\u3164b",
                                 "a\u2800b", "a\u200db", "a\ufe0fb", "1\ufe0f2", "❤\ufe0f\ufe0f"])
def test_text_that_could_look_different_in_a_terminal_is_refused(bad):
    with pytest.raises(Refused):
        limits.check_text(bad)


def test_ordinary_text_with_lines_and_joined_emoji_is_fine():
    text = "one\ntwo 👩‍🚀 ❤️ 👩🏽‍💻 🏳️‍🌈 1️⃣ ‼️ ↔️ ™️ 日本 é"
    assert limits.check_text(text) == text


def test_media_is_judged_by_its_bytes(tmp_path):
    assert media.inspect(png(tmp_path / "a.png"))["mime"] == "image/png"
    clip = media.inspect(mp4(tmp_path / "a.mp4", seconds=12))
    assert (clip["kind"], clip["seconds"]) == ("video", 12)
    fake = tmp_path / "b.png"
    fake.write_bytes(b"not a picture")
    for bad in (fake, tmp_path / "none.png", mp4(tmp_path / "s.mp4", seconds=2), mp4(tmp_path / "l.mp4", seconds=1201), mp4(tmp_path / "t.mp4", size=70_000)):
        with pytest.raises(Refused):
            media.inspect(bad)
    whole = mp4(tmp_path / "w.mp4").read_bytes()
    for cut in (30, 50):  # inside the moov box
        broken = tmp_path / "cut.mp4"
        broken.write_bytes(whole[:20] + (cut - 20).to_bytes(4, "big") + whole[24:cut] + (1).to_bytes(4, "big") + b"mdat" + bytes(90_000))
        with pytest.raises(Refused):
            media.inspect(broken)
    big = tmp_path / "big.png"
    big.write_bytes(png(tmp_path / "c.png").read_bytes() + bytes(5_000_001))
    with pytest.raises(Refused, match="5 MB"):
        media.inspect(big)


def make(tmp_path, **kw):
    args = {"x": "On X", "linkedin": "On LinkedIn", "root": tmp_path / "store"}
    return drafts.create(**{**args, **kw})


def test_a_draft_copies_its_media_and_is_private(tmp_path):
    source = png(tmp_path / "a.png")
    d = make(tmp_path, images=[(source, "A blue square")])
    source.write_bytes(b"changed later")
    again = drafts.load(d.id, root=tmp_path / "store")
    assert again.media[0].read() == png(tmp_path / "b.png").read_bytes()
    assert again.media[0].alt == "A blue square"
    assert stat.S_IMODE(d.dir.stat().st_mode) == 0o700
    assert stat.S_IMODE((d.dir / "post.json").stat().st_mode) == 0o600


def test_changed_or_planted_draft_files_are_refused(tmp_path):
    d = make(tmp_path, images=[(png(tmp_path / "a.png"), "A")])
    d.media[0].path.write_bytes(b"swapped")
    with pytest.raises(Refused, match="changed"):
        d.media[0].read()
    record = json.loads((d.dir / "post.json").read_text())
    record["media"][0]["file"] = "../../../etc/hosts"
    (d.dir / "post.json").write_text(json.dumps(record))
    with pytest.raises(Refused):
        drafts.load(d.id, root=tmp_path / "store")
    with pytest.raises(Refused):
        drafts.load("../x", root=tmp_path / "store")


@pytest.mark.parametrize("change, message", [
    ({"x": None, "linkedin": None}, "text for"),
    ({"linkedin": "on  x"}, "same text"),
    ({"x": "a" * 281}, "281 of 280"),
    ({"linkedin": "a" * 3001}, "3001 of 3000"),
    ({"link": "http://example.com"}, "https"),
    ({"link": "https://example.com/a"}, "link-title"),
    ({"link_title": "T"}, "without --link"),
])
def test_what_a_site_would_refuse_is_refused_at_once(tmp_path, change, message):
    with pytest.raises(Refused, match=message):
        make(tmp_path, **change)
    assert not (tmp_path / "store").exists() or not list((tmp_path / "store").iterdir())


def test_media_combinations(tmp_path):
    img, clip = (png(tmp_path / "a.png"), "A"), mp4(tmp_path / "v.mp4")
    for bad in ({"images": [img] * 5}, {"images": [img], "video": clip}, {"images": [(img[0], "")]}):
        with pytest.raises(Refused):
            make(tmp_path, **bad)


def test_the_link_goes_where_each_site_wants_it(tmp_path):
    card = make(tmp_path, link="https://youtu.be/abc", link_title="The film")
    assert card.text("x") == "On X\n\nhttps://youtu.be/abc"
    assert card.text("linkedin") == "On LinkedIn"
    with_media = make(tmp_path, link="https://youtu.be/abc", images=[(png(tmp_path / "a.png"), "A")])
    assert with_media.text("linkedin") == "On LinkedIn\n\nhttps://youtu.be/abc"


@pytest.mark.parametrize("kw, price", [({}, "$0.015"), ({"link": "https://a.co/b", "link_title": "T"}, "$0.200")])
def test_the_preview_shows_everything_and_the_price(tmp_path, kw, price):
    text = drafts.preview(make(tmp_path, **kw))
    assert "On X" in text and "On LinkedIn" in text and price in text
    assert "public" in text.lower()


def test_the_price_counts_alt_text(tmp_path):
    img = (png(tmp_path / "a.png"), "A blue square")
    text = drafts.preview(make(tmp_path, images=[img, img]))
    assert "$0.025" in text and "A blue square" in text


def test_only_one_run_can_hold_a_draft(tmp_path):
    d = make(tmp_path)
    with drafts.locked(d), pytest.raises(Refused, match="already"):
        with drafts.locked(drafts.load(d.id, root=tmp_path / "store")):
            pass
    with drafts.locked(d):
        pass
