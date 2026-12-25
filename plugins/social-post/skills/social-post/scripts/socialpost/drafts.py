"""Drafts: one private folder per post, holding the text, a copy of the media, and what happened on each site."""

import contextlib
import hashlib
import re
import secrets
import shutil
import time
from urllib.parse import urlsplit

from . import limits, media
from .common import HOME, NAMES, SITES, Refused, lock, private_dir, read_json, write_json

POSTS = HOME / "posts"
_ID = re.compile(r"^\d{8}-[0-9a-f]{6}$")
_FILE = re.compile(r"^media-\d\.(png|jpg|mp4)$")
_EXT = {"image/png": "png", "image/jpeg": "jpg", "video/mp4": "mp4"}


def _sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class Media:
    def __init__(self, folder, entry):
        if not _FILE.match(str(entry.get("file"))):
            raise Refused("the draft names a file outside its folder")
        self.path = folder / entry["file"]
        self.kind, self.mime, self.size = entry["kind"], entry["mime"], entry["size"]
        self.alt, self.sha256 = entry["alt"], entry["sha256"]

    def read(self):
        """The bytes that were approved, or a refusal."""
        data = self.path.read_bytes() if self.path.is_file() and not self.path.is_symlink() else b""
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise Refused(f"{self.path} changed since the draft was made; make a new draft")
        return data


class Draft:
    def __init__(self, folder, record):
        self.dir, self.id, self.record = folder, folder.name, record
        self.media = [Media(folder, m) for m in record["media"]]
        self.link, self.link_title = record["link"], record["link_title"]
        self.ai_media = record["ai_media"]
        self.sites = [s for s in SITES if s in record["sites"]]

    def text(self, site):
        """The text as it goes out. X always carries the link in the text; LinkedIn only next to media, else it is a card."""
        text = self.record["sites"][site]["text"]
        in_text = self.link and (site == "x" or self.media)
        return f"{text}\n\n{self.link}" if in_text else text

    def state(self, site):
        return self.record["sites"][site]

    def refresh(self):
        """Takes over what other runs recorded since this draft was shown. Refuses when what was shown is no longer what is on disk."""
        now = read_json(self.dir / "post.json")
        if _content(now) != _content(self.record):
            raise Refused(f"draft {self.id} changed after it was shown; run the command again")
        self.record = now

    def save_site(self, site, **change):
        self.record["sites"][site].update(change)
        write_json(self.dir / "post.json", self.record)


def _content(record):
    """The parts of a record that go out, without what happened on each site."""
    try:
        return {**record, "sites": {s: v["text"] for s, v in record["sites"].items()}}
    except (KeyError, TypeError, AttributeError) as err:
        raise Refused("the draft is damaged; make a new one") from err


def _check_link(link, title, needs_title):
    if link is None:
        if title:
            raise Refused("--link-title was given without --link")
        return
    parts = urlsplit(link)
    if parts.scheme != "https" or not parts.hostname or not re.fullmatch(r"[\x21-\x7e]+", link):
        raise Refused("--link must be one https address")
    if needs_title and not title:
        raise Refused("LinkedIn shows a link as a card, which needs --link-title")
    if title and len(limits.check_text(title)) > 400:
        raise Refused("--link-title is over 400 characters")


def create(x=None, linkedin=None, images=(), video=None, link=None, link_title=None, ai_media=False, root=None):
    """Checks everything a site would refuse, then writes the draft. No network and no secret."""
    texts = {s: limits.check_text(t.strip()) for s, t in (("x", x), ("linkedin", linkedin)) if t is not None}
    if not texts:
        raise Refused("give text for X, LinkedIn or both")
    if len({" ".join(t.split()).casefold() for t in texts.values()}) < len(texts):
        raise Refused("X and LinkedIn have the same text; write one for each site")
    if video and images:
        raise Refused("a post has images or one video, not both")
    if len(images) > limits.MAX_IMAGES:
        raise Refused(f"at most {limits.MAX_IMAGES} images")
    _check_link(link, link_title, "linkedin" in texts and not images and not video)

    entries, sources = [], [*images, *([(video, "")] if video else [])]
    for i, (path, alt) in enumerate(sources):
        info = media.inspect(path)
        if info["kind"] != ("video" if video else "image"):
            raise Refused(f"{path} is a {info['kind']}")
        if info["kind"] == "image" and not 0 < len(limits.check_text(alt or " ")) <= limits.MAX_ALT:
            raise Refused(f"{path} needs alt text of up to {limits.MAX_ALT} characters")
        entries.append({"file": f"media-{i}.{_EXT[info['mime']]}", "alt": alt, **{k: info[k] for k in ("kind", "mime", "size")}})

    folder = (root or POSTS) / f"{time.strftime('%Y%m%d')}-{secrets.token_hex(3)}"
    record = {"version": 1, "link": link, "link_title": link_title, "ai_media": bool(ai_media), "media": entries,
              "sites": {s: {"text": t, "state": "ready"} for s, t in texts.items()}}
    draft = Draft(folder, {**record, "media": [{**e, "sha256": ""} for e in entries]})
    for site, count, most in (("x", limits.x_length, limits.X_MAX), ("linkedin", len, limits.LINKEDIN_MAX)):
        if site in texts and count(draft.text(site)) > most:
            raise Refused(f"the {NAMES[site]} text is {count(draft.text(site))} of {most} characters")

    private_dir(folder.parent)
    private_dir(folder)
    for (path, _), entry in zip(sources, entries):
        shutil.copyfile(path, folder / entry["file"])
        (folder / entry["file"]).chmod(0o600)
        entry["sha256"] = _sha(folder / entry["file"])
    write_json(folder / "post.json", record)
    return load(folder.name, root)


def load(draft_id, root=None):
    if not _ID.match(draft_id):
        raise Refused(f'"{draft_id}" is not a draft id')
    folder = (root or POSTS) / draft_id
    record = read_json(folder / "post.json")
    try:
        draft = Draft(folder, record)
        for site in draft.sites:
            limits.check_text(draft.text(site))
        for text in (*(m.alt for m in draft.media if m.alt), draft.link_title):
            if text:
                limits.check_text(text)
        return draft
    except (KeyError, TypeError, AttributeError) as err:
        raise Refused(f"draft {draft_id} is damaged; make a new one") from err


def preview(draft, sites=None):
    """Exactly what goes out, for the person to read before the tap."""
    out = []
    for site in sites or draft.sites:
        text = draft.text(site)
        used, most = (limits.x_length(text), limits.X_MAX) if site == "x" else (len(text), limits.LINKEDIN_MAX)
        out += [f"--- {NAMES[site]}, public ({used} of {most} characters)", text]
        if site == "linkedin" and draft.link and not draft.media:
            out.append(f"[link card] {draft.link_title}\n            {draft.link}")
        if site == "x":
            out.append(f"--- X charges about ${limits.x_price(text, sum(1 for m in draft.media if m.alt)):.3f}")
    for m in draft.media:
        out.append(f"[{m.kind}] {m.path}" + (f"\n        alt text: {m.alt}" if m.alt else ""))
    if draft.ai_media:
        out.append("[X label] made with AI")
    return "\n".join(out)


@contextlib.contextmanager
def locked(draft):
    """One run per draft, working from what is on disk now."""
    with lock(draft.dir / "lock", f"another run is already sending {draft.id}"):
        draft.refresh()
        yield
