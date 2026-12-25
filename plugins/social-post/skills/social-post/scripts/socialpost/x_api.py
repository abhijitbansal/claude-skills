"""X API v2, for the account that signed in."""

import html
import re
import secrets
import time
from datetime import datetime, timezone

from .http import NoAnswer, Rejected, parsed, request

BASE = "https://api.x.com"
CHUNK = 4 * 1024 * 1024
MAX_WAIT = 20 * 60
CLOCK_SLACK = 120


class X:
    def __init__(self, token, base=BASE, sleep=time.sleep):
        self._token, self._base, self._sleep, self._me = token, base, sleep, None

    def _call(self, method, path, what, **kw):
        return request(method, self._base + path, base=self._base, what=f"X {what}", token=self._token, **kw)[1]

    def me(self):
        if self._me is None:
            data = parsed(self._call("GET", "/2/users/me", "sign-in"), "X sign-in", "data")
            if not re.fullmatch(r"\w{1,30}", str(data.get("username"))):
                raise NoAnswer("X sign-in: the site's answer could not be read")
            self._me = {"id": str(data["id"]), "name": str(data["username"])}
        return self._me

    def upload(self, item):
        data = item.read()
        category = "tweet_video" if item.kind == "video" else "tweet_image"
        start = {"media_type": item.mime, "total_bytes": len(data), "media_category": category}
        media = str(parsed(self._call("POST", "/2/media/upload/initialize", "upload", as_json=start), "X upload", "data", "id"))
        for index, at in enumerate(range(0, len(data), CHUNK)):
            body, kind = _form(index, data[at:at + CHUNK])
            self._call("POST", f"/2/media/upload/{media}/append", "upload", data=body, headers={"Content-Type": kind})
        done = parsed(self._call("POST", f"/2/media/upload/{media}/finalize", "upload", data=b""), "X upload", "data")
        self._wait(media, done.get("processing_info"))
        if item.alt:
            self._call("POST", "/2/media/metadata", "alt text", as_json={"id": media, "metadata": {"alt_text": {"text": item.alt}}})
        return media

    def _wait(self, media, info):
        waited = 0
        while info and info.get("state") != "succeeded":
            if info.get("state") == "failed":
                raise Rejected("X could not process the video", 0)
            if waited > MAX_WAIT:
                raise NoAnswer("X is still processing the video; run the same command again later")
            pause = min(max(int(info.get("check_after_secs") or 5), 1), 60)
            self._sleep(pause)
            waited += pause
            info = parsed(self._call("GET", f"/2/media/upload?command=STATUS&media_id={media}", "upload"), "X upload", "data").get("processing_info")

    def create(self, draft, uploaded):
        body = {"text": draft.text("x")}
        if uploaded:
            body["media"] = {"media_ids": uploaded}
        if draft.ai_media:
            body["made_with_ai"] = True
        answer = self._call("POST", "/2/tweets", "post", as_json=body)
        return self._posted(str(parsed(answer, "X post", "data", "id")))

    def _posted(self, post_id):
        if not re.fullmatch(r"\d{1,30}", post_id):
            raise NoAnswer("X post: the site's answer named no post")
        return {"id": post_id, "url": f"https://x.com/{self.me()['name']}/status/{post_id}"}

    def find(self, draft, since):
        """The post with this text among the account's latest, made after `since`, or None."""
        self._sleep(5)
        path = f"/2/users/{self.me()['id']}/tweets?max_results=5&tweet.fields=entities,created_at"
        for post in parsed(self._call("GET", path, "lookup"), "X lookup").get("data") or []:
            if _seconds(post.get("created_at")) < since - CLOCK_SLACK:
                continue
            text = post["text"]
            for url in (post.get("entities") or {}).get("urls") or []:
                text = text.replace(url["url"], url.get("expanded_url") or "")
            if _same(html.unescape(text), draft.text("x")):
                return self._posted(str(post["id"]))
        return None

    def delete(self, post_id):
        if parsed(self._call("DELETE", f"/2/tweets/{post_id}", "delete"), "X delete", "data", "deleted") is not True:
            raise NoAnswer("X did not confirm the delete")


def _seconds(created_at):
    """The time of a post, or 0 when X did not say, so that it is not taken for the new one."""
    try:
        return datetime.strptime(created_at[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return 0


def _same(posted, wanted):
    """X adds a link to attached media at the end, so the posted text may be longer by one link."""
    a, b = posted.split(), wanted.split()
    return a == b or (len(a) == len(b) + 1 and a[:-1] == b and a[-1].startswith("https://"))


def _form(index, chunk):
    edge = secrets.token_hex(16)
    head = (f'--{edge}\r\nContent-Disposition: form-data; name="segment_index"\r\n\r\n{index}\r\n'
            f'--{edge}\r\nContent-Disposition: form-data; name="media"; filename="media"\r\nContent-Type: application/octet-stream\r\n\r\n')
    return head.encode() + chunk + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"
