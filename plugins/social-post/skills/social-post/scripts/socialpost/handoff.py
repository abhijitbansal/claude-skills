"""Hands a draft to the person: the text on the clipboard, the media in Finder, the site's composer in the browser. No secret and no site API."""

import os
import subprocess
from pathlib import Path

from . import drafts, limits
from .common import Refused

COMPOSE = {"x": "https://x.com/compose/post", "linkedin": "https://www.linkedin.com/preload/sharebox/"}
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


def hand_over(draft, site, mac, again=False):
    """Returns what failed after the copy. `opened` is on disk before the text can be pasted, so `send` can never post it too."""
    with drafts.locked(draft):
        before = dict(draft.state(site))
        if before["state"] not in (("ready", "opened") if again else ("ready",)):
            return None
        for item in draft.media:
            item.read()
        text = text_for(draft, site)
        draft.save_site(site, state="opened")
        try:
            mac(["/usr/bin/pbcopy"], text)
        except Refused:
            draft.save_site(site, state=before["state"])
            raise
    steps = [["/usr/bin/open", "-R", *(str(item.path) for item in draft.media)]] if draft.media else []
    failed = []
    for args in [*steps, ["/usr/bin/open", COMPOSE[site]]]:
        try:
            mac(args)
        except Refused as err:
            failed.append(str(err))
    return failed
