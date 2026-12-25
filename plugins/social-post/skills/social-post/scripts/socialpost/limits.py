"""What each site accepts, and how its text is counted and escaped."""

import re
import unicodedata

from .common import Refused

X_MAX = 280
X_LINK_LENGTH = 23
LINKEDIN_MAX = 3000
MAX_IMAGES = 4
MAX_ALT = 1000
X_PRICE_POST = 0.015
X_PRICE_LINK_POST = 0.200
X_PRICE_ALT = 0.005

# X turns bare domains into links too. This also matches "done.Next": a price that is too high is the safe mistake.
_LINK = re.compile(r"https?://\S+|(?<![\w@.-])(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?(?![\w.]*\w@)", re.I)
# Characters X counts as one; every other counts as two. A joined emoji is over-counted, which only refuses early.
_LIGHT = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
_LINKEDIN_RESERVED = re.compile(r"[\\|{}@\[\]()<>#*_~]")
_HASHTAG = re.compile(r"(?<!\S)#([^\W_]+)(?=[\s.,!?;:]|$)")
_JOINERS = {"\u200d", "\ufe0f"}


def check_text(text):
    """Refuses characters that could make a terminal show something other than what is posted."""
    if not text.strip():
        raise Refused("the text is empty")
    for ch in text:
        if ch != "\n" and ch not in _JOINERS and unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Zl", "Zp"):
            raise Refused(f"the text holds a hidden character (U+{ord(ch):04X}); remove it")
    return text


def x_has_link(text):
    return _LINK.search(text) is not None


def x_length(text):
    text = unicodedata.normalize("NFC", text)
    links = _LINK.findall(text)
    rest = _LINK.sub("", text)
    return X_LINK_LENGTH * len(links) + sum(1 if any(a <= ord(c) <= b for a, b in _LIGHT) else 2 for c in rest)


def x_price(text, alts):
    return (X_PRICE_LINK_POST if x_has_link(text) else X_PRICE_POST) + X_PRICE_ALT * alts


def linkedin_commentary(text):
    """LinkedIn's "little" format: reserved characters are escaped, and a plain #word stays a hashtag."""
    out, at = [], 0
    for tag in _HASHTAG.finditer(text):
        out += [_escape(text[at:tag.start()]), "{hashtag|\\#|", tag.group(1), "}"]
        at = tag.end()
    return "".join([*out, _escape(text[at:])])


def _escape(text):
    return _LINKEDIN_RESERVED.sub(lambda m: "\\" + m.group(0), text)
