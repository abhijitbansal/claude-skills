"""Sends a draft: at most once per site, whatever goes wrong.

A site's state is `ready` (nothing was posted), `unknown` (it may have been), `opened` (a person posts it by hand)
or `posted`. `unknown` is on disk before the create call, so a crash can only leave a draft too careful, never ready to post again.
"""

import time

from . import drafts
from .common import NAMES, Refused
from .http import Rejected, told


def _finish(draft, site, post):
    draft.state(site).pop("error", None)
    draft.save_site(site, state="posted", **post)


def _look_up(draft, site, client):
    try:
        found = client.find(draft, draft.state(site)["since"])
    except Exception:  # whatever went wrong, the post stays unconfirmed and the person is asked to look
        found = None
    if found:
        _finish(draft, site, found)


def _send_one(draft, site, client):
    state = draft.state(site)["state"]
    if state in ("posted", "opened"):
        return
    if state == "unknown":
        _look_up(draft, site, client)
        return
    try:
        client.me()
        uploaded = [client.upload(item) for item in draft.media]
    except Exception as err:  # nothing was posted, and the other site must still get its turn
        draft.save_site(site, error=told(err))
        return
    draft.save_site(site, state="unknown", since=int(time.time()), error=f"{NAMES[site]} never confirmed the post, so it may be there")
    try:
        _finish(draft, site, client.create(draft, uploaded))
    except Rejected as err:
        draft.save_site(site, state="ready", error=str(err))
    except Exception:  # from here on, anything but a clear no may mean that the post exists
        _look_up(draft, site, client)


def send(draft, clients):
    """Returns {site: {"state", "url", "error"}} for the draft's sites that have a client. One site's failure never stops the other."""
    clients = {site: client for site, client in clients.items() if site in draft.sites}
    with drafts.locked(draft):
        for site, client in clients.items():
            _send_one(draft, site, client)
    return {s: {k: v for k, v in draft.state(s).items() if k != "text"} for s in clients}


def resolve(draft, site, posted):
    """The person looked: `posted` is the post's address, or None when it is not there and may be sent again."""
    with drafts.locked(draft):
        if site not in draft.sites or draft.state(site)["state"] not in ("unknown", "opened"):
            raise Refused(f"there is nothing to resolve for {NAMES[site]}")
        if posted is None:
            draft.state(site).pop("error", None)
            draft.save_site(site, state="ready")
        else:
            _finish(draft, site, {"url": posted})
