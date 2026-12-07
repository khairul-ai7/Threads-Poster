"""Official Threads API helpers. No scraping; all requests use the Meta Graph API."""
from __future__ import annotations
import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error

GRAPH_BASE = os.getenv("THREADS_GRAPH_BASE", "https://graph.threads.net/v1.0").rstrip("/")

class ThreadsAPIError(RuntimeError):
    pass

class ThreadsAPI:
    def __init__(self, token=None, user_id=None, timeout=30):
        self.token = token or os.getenv("THREADS_TOKEN", "")
        self.user_id = user_id or os.getenv("THREADS_USER_ID", "")
        self.timeout = timeout
        if not self.token:
            raise ThreadsAPIError("THREADS_TOKEN belum ditetapkan.")
        if not self.user_id:
            raise ThreadsAPIError("THREADS_USER_ID belum ditetapkan.")

    def _request(self, method, path, params=None):
        params = dict(params or {})
        params["access_token"] = self.token
        url = f"{GRAPH_BASE}/{path.lstrip('/')}"
        data = None
        headers = {"Accept": "application/json"}
        if method.upper() == "GET":
            url += "?" + urllib.parse.urlencode(params)
        else:
            data = urllib.parse.urlencode(params).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                payload = response.read().decode("utf-8")
                return json.loads(payload) if payload else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise ThreadsAPIError(f"Threads API HTTP {exc.code}: {body[:1200]}") from exc
        except urllib.error.URLError as exc:
            raise ThreadsAPIError(f"Ralat rangkaian Threads API: {exc}") from exc

    def keyword_search(self, keyword, limit=25, search_type="RECENT"):
        """Needs threads_keyword_search for public results; otherwise results may be own posts only."""
        if not keyword or not keyword.strip():
            raise ValueError("Keyword kosong.")
        return self._request("GET", "keyword_search", {
            "q": keyword.strip(),
            "search_type": search_type.upper(),
            "search_mode": "KEYWORD",
            "limit": max(1, min(int(limit), 100)),
            "fields": "id,text,media_type,permalink,timestamp,username,has_replies,is_quote_post,is_reply",
        }).get("data", [])

    def create_reply(self, post_id, text):
        """Create and publish a reply. Requires suitable reply-management permission."""
        text = (text or "").strip()
        if not post_id or not text:
            raise ValueError("post_id dan text diperlukan.")
        if len(text) > 500:
            raise ValueError("Balasan melebihi had 500 aksara.")
        container = self._request("POST", f"{self.user_id}/threads", {
            "media_type": "TEXT",
            "text": text,
            "reply_to_id": post_id,
        })
        creation_id = container.get("id")
        if not creation_id:
            raise ThreadsAPIError(f"Container balasan tidak mengembalikan id: {container}")
        published = self._request("POST", f"{self.user_id}/threads_publish", {
            "creation_id": creation_id,
        })
        return published

    def get_own_posts(self, limit=25):
        return self._request("GET", f"{self.user_id}/threads", {
            "fields": "id,text,permalink,timestamp,media_type",
            "limit": max(1, min(int(limit), 100)),
        }).get("data", [])

    def get_post_replies(self, post_id, limit=25):
        return self._request("GET", f"{post_id}/replies", {
            "fields": "id,text,username,timestamp,permalink",
            "limit": max(1, min(int(limit), 100)),
        }).get("data", [])
