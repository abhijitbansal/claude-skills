"""Hands a draft to the person: the text on the clipboard, the media in Finder, the site's composer in the browser. No secret and no site API."""

import os
import subprocess
from pathlib import Path

from . import drafts, limits
from .common import NAMES, Refused

COMPOSE = {"x": "https://x.com/compose/post", "linkedin": "https://www.linkedin.com/feed/?shareActive=true"}
TIMEOUT = 30


def run_mac(args, text=None):
    """Runs one macOS program, with `text` on its input. pbcopy reads bytes in the locale's encoding, so the locale is set."""
    try:
        subprocess.run(args, input=None if text is None else text.encode(), env={**os.environ, "LC_ALL": "en_US.UTF-8"},
                       capture_output=True, check=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as err:
        raise Refused(f"{Path(args[0]).name} failed") from err


def text_for(draft, site):
    """The text to paste. The LinkedIn link card is made from a link in the text, so the link is always in it."""
    text = draft.text(site)
    if site == "linkedin" and draft.link and not draft.media:
        text = f"{text}\n\n{draft.link}"
        if len(text) > limits.LINKEDIN_MAX:
            raise Refused(f"with its link the LinkedIn text is {len(text)} of {limits.LINKEDIN_MAX} characters")
    return text


def hand_over(draft, site, mac):
    """False when the post is, or may be, on the site already. `opened` is on disk before the site opens, so `send` can never post it too."""
    with drafts.locked(draft):
        if draft.state(site)["state"] not in ("ready", "opened"):
            return False
        for item in draft.media:
            item.read()
        mac(["/usr/bin/pbcopy"], text_for(draft, site))
        draft.state(site).pop("error", None)
        draft.save_site(site, state="opened")
    if draft.media:
        mac(["/usr/bin/open", "-R", *(str(item.path) for item in draft.media)])
    mac(["/usr/bin/open", COMPOSE[site]])
    return True
