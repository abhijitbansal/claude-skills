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

# X turns bare domains into links too, in any script. The price check also takes "done.Next" or a file name for one: too high is the safe mistake.
_MAYBE_LINK = re.compile(r"https?://|\w\.[^\W\d_]{2,}", re.I)
_URL = re.compile(r"(?<![A-Za-z0-9_@#$])https?://(?:[a-z0-9-]+\.)+[a-z]{2,}(?:[:/?#][\x21-\x7e]*)?", re.I)
_BARE = re.compile(r"(?:[\w-]+\.)+[^\W\d_]{2,}(?:/[\x21-\x7e]*)?")
_URL_TAIL = ".,;:!?'\")]}>"
# Characters X counts as one; every other counts as two. A joined emoji is over-counted, which only refuses early.
_LIGHT = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
_LINKEDIN_RESERVED = re.compile(r"[\\|{}@\[\]()<>#*_~]")
_HASHTAG = re.compile(r"(?<!\S)#([^\W_]+)(?=[\s.,!?;:]|$)")
# Characters that show as nothing although their category does not say so.
_INVISIBLE = ((0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F),
              (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0xE0000, 0xE0FFF))
_EMOJI_SIGNS = "‼⁉〰〽↔⤴⤵◻◼◽◾"
_HIDDEN = ("Cc", "Cf", "Cs", "Co", "Zl", "Zp")


def _is_emoji(ch):
    return ch != "" and (unicodedata.category(ch) == "So" or ch in _EMOJI_SIGNS or 0x1F3FB <= ord(ch) <= 0x1F3FF)


def _joins_emoji(text, i):
    """Whether the variation selector or joiner at `i` is part of an emoji, the only place where it is not a way to hide something."""
    before, after = text[i - 1:i], text[i + 1:i + 2]
    if text[i] == "\ufe0f":
        return _is_emoji(before) or (before != "" and before in "0123456789#*" and after == "\u20e3")
    return text[i] == "\u200d" and (_is_emoji(before) or before == "\ufe0f") and _is_emoji(after)


def check_text(text):
    """Refuses characters that could make a terminal show something other than what is posted."""
    if not text.strip():
        raise Refused("the text is empty")
    for i, ch in enumerate(text):
        hidden = unicodedata.category(ch) in _HIDDEN or any(a <= ord(ch) <= b for a, b in _INVISIBLE)
        if hidden and ch != "\n" and not _joins_emoji(text, i):
            raise Refused(f"the text holds a hidden character (U+{ord(ch):04X}); remove it")
    return text


def x_has_link(text):
    return _MAYBE_LINK.search(text) is not None


def _weight(text):
    return sum(1 if any(a <= ord(c) <= b for a, b in _LIGHT) else 2 for c in text)


def x_length(text):
    """X's count. Where X may or may not see a link, the larger count, which only refuses early."""
    total, rest, at = 0, [], 0
    text = unicodedata.normalize("NFC", text)
    for url in _URL.finditer(text):
        end = url.start() + len(url.group(0).rstrip(_URL_TAIL))
        rest.append(text[at:url.start()])
        total, at = total + X_LINK_LENGTH, end
    for part in [*rest, text[at:]]:
        total += _weight(part) + sum(max(0, X_LINK_LENGTH - _weight(m.group(0))) for m in _BARE.finditer(part))
    return total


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
