"""LinkedIn's posting API, for the member who signed in."""

import re
import time
from urllib.parse import quote

from .common import printable
from .http import NoAnswer, Rejected, parsed, request
from .limits import linkedin_commentary

BASE = "https://api.linkedin.com"
VERSION = "202611"  # LinkedIn retires each version after about a year: this one on 2027-11-16
POLL = 10
MAX_WAIT = 20 * 60
BLIND_WAIT = 60


class LinkedIn:
    def __init__(self, token, base=BASE, sleep=time.sleep, visibility="PUBLIC"):
        self._token, self._base, self._sleep, self._visibility, self._me = token, base, sleep, visibility, None

    def _call(self, method, url, what, **kw):
        head = {"Linkedin-Version": VERSION, "X-Restli-Protocol-Version": "2.0.0", **kw.pop("headers", {})}
        url = url if url.startswith("http") else self._base + url
        return request(method, url, base=self._base, what=f"LinkedIn {what}", token=self._token, headers=head, **kw)

    def me(self):
        if self._me is None:
            body = self._call("GET", "/v2/userinfo", "sign-in")[1]
            self._me = {"id": f"urn:li:person:{parsed(body, 'LinkedIn sign-in', 'sub')}", "name": printable(parsed(body, "LinkedIn sign-in", "name"))}
        return self._me

    def upload(self, item):
        data = item.read()
        return self._video(data) if item.kind == "video" else self._image(data)

    def _image(self, data):
        body = self._call("POST", "/rest/images?action=initializeUpload", "upload", as_json={"initializeUploadRequest": {"owner": self.me()["id"]}})[1]
        value = parsed(body, "LinkedIn upload", "value")
        self._call("PUT", value["uploadUrl"], "upload", data=data, headers={"Content-Type": "application/octet-stream"})
        return value["image"]

    def _video(self, data):
        start = {"owner": self.me()["id"], "fileSizeBytes": len(data), "uploadCaptions": False, "uploadThumbnail": False}
        value = parsed(self._call("POST", "/rest/videos?action=initializeUpload", "upload", as_json={"initializeUploadRequest": start})[1], "LinkedIn upload", "value")
        parts = []
        for part in value["uploadInstructions"]:
            head = self._call("PUT", part["uploadUrl"], "upload", data=data[part["firstByte"]:part["lastByte"] + 1], headers={"Content-Type": "application/octet-stream"})[0]
            if not head.get("ETag"):
                raise NoAnswer("LinkedIn upload: a part was not confirmed")
            parts.append(head["ETag"].strip('"'))
        end = {"video": value["video"], "uploadToken": value.get("uploadToken") or "", "uploadedPartIds": parts}
        self._call("POST", "/rest/videos?action=finalizeUpload", "upload", as_json={"finalizeUploadRequest": end})
        self._wait(value["video"])
        return value["video"]

    def _wait(self, video):
        for _ in range(MAX_WAIT // POLL):
            try:
                body = self._call("GET", f"/rest/videos/{quote(video, safe='')}", "video check")[1]
            except Rejected as err:
                if err.status != 403:
                    raise
                self._sleep(BLIND_WAIT)  # this app may not ask, so give LinkedIn a minute; a post made too early is refused
                return
            status = parsed(body, "LinkedIn video check", "status")
            if status == "AVAILABLE":
                return
            if status == "PROCESSING_FAILED":
                raise Rejected(f"LinkedIn could not process the video ({printable(parsed(body, 'LinkedIn video check').get('processingFailureReason', 'no reason given'))})", 0)
            self._sleep(POLL)
        raise NoAnswer("LinkedIn is still processing the video; run the same command again later")

    def create(self, draft, uploaded):
        body = {
            "author": self.me()["id"], "commentary": linkedin_commentary(draft.text("linkedin")), "visibility": self._visibility,
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False,
        }
        media = [{"id": urn, **({"altText": m.alt} if m.alt else {})} for urn, m in zip(uploaded, draft.media)]
        if len(media) > 1:
            body["content"] = {"multiImage": {"images": media}}
        elif media:
            body["content"] = {"media": media[0]}
        elif draft.link:
            body["content"] = {"article": {"source": draft.link, "title": draft.link_title}}
        urn = self._call("POST", "/rest/posts", "post", as_json=body)[0].get("x-restli-id")
        if not re.fullmatch(r"urn:li:(share|ugcPost|activity):\d+", urn or ""):
            raise NoAnswer("LinkedIn post: the site's answer named no post")
        return {"id": urn, "url": f"https://www.linkedin.com/feed/update/{urn}"}

    def find(self, draft, since):
        return None  # LinkedIn does not let this app list posts

    def delete(self, urn):
        self._call("DELETE", f"/rest/posts/{quote(urn, safe='')}", "delete", headers={"X-RestLi-Method": "DELETE"})
