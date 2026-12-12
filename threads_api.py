
"""Official Threads Graph API client. No scraping or browser automation."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from config import settings
from affiliate_media import is_approved_hook_url


class ThreadsAPIError(RuntimeError):
    pass


class ThreadsObjectUnavailable(ThreadsAPIError):
    """Meta cannot currently read the requested object (100/33)."""


class ThreadsAPI:
    def __init__(
        self,
        token: str | None = None,
        user_id: str | None = None,
        timeout: int = 45,
        retries: int = 3,
    ):
        self.token = (token or settings.threads_token).strip()
        self.user_id = (user_id or settings.threads_user_id).strip()
        self.base_url = settings.threads_base_url
        self.timeout = timeout
        self.retries = max(1, retries)

        if not self.token:
            raise ThreadsAPIError("THREADS_TOKEN belum ditetapkan.")

        if not self.user_id:
            raise ThreadsAPIError("THREADS_USER_ID belum ditetapkan.")

    def _request(self, method: str, path: str, params=None):
        method = method.upper()
        params = dict(params or {})
        # Only text or an explicitly reviewed affiliate hook may be published.
        if method == "POST" and path.strip("/") == f"{self.user_id}/threads":
            media = params.get("media_type")
            image_ok = (
                media == "IMAGE"
                and is_approved_hook_url(params.get("image_url"))
                and not any(key in params for key in ("video_url", "children", "is_carousel_item", "reply_to_id"))
            )
            text_ok = media == "TEXT" and not any(
                key in params for key in ("image_url", "video_url", "children", "is_carousel_item")
            )
            if not (image_ok or text_ok):
                raise ValueError("Qalesya hanya membenarkan post teks atau gambar affiliate yang diluluskan.")
        params["access_token"] = self.token

        url = f"{self.base_url}/{path.lstrip('/')}"
        body = None
        headers = {"Accept": "application/json"}

        if method == "GET":
            url += "?" + urllib.parse.urlencode(params)
        else:
            body = urllib.parse.urlencode(params).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        retry_codes = {429, 500, 502, 503, 504}

        for attempt in range(self.retries):
            request = urllib.request.Request(
                url,
                data=body,
                headers=headers,
                method=method,
            )

            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.timeout
                ) as response:
                    raw = response.read().decode("utf-8")
                    return json.loads(raw) if raw else {}

            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(
                    "utf-8",
                    errors="replace"
                )

                if method == "GET" and exc.code == 400:
                    try:
                        payload = json.loads(detail)
                    except ValueError:
                        payload = None
                    error = payload.get("error") if isinstance(payload, dict) else None
                    if isinstance(error, dict) and (error.get("code"), error.get("error_subcode")) == (100, 33):
                        raise ThreadsObjectUnavailable("Meta tidak dapat membaca objek ini (100/33).") from None

                if exc.code not in retry_codes:
                    raise ThreadsAPIError(
                        f"Threads API HTTP {exc.code}: {detail[:1200]}"
                    ) from None

                if attempt == self.retries - 1:
                    raise ThreadsAPIError(
                        f"Threads API HTTP {exc.code} selepas "
                        f"{self.retries} cubaan: {detail[:1200]}"
                    ) from None

                wait = min(30, 3 * (2 ** attempt))
                print(
                    f"[Threads API] HTTP {exc.code}; "
                    f"cuba semula dalam {wait}s."
                )
                time.sleep(wait)

            except (
                TimeoutError,
                urllib.error.URLError,
                ConnectionError
            ) as exc:
                if attempt == self.retries - 1:
                    raise ThreadsAPIError(
                        f"Ralat sambungan Threads API: {exc}"
                    ) from None

                wait = min(30, 3 * (2 ** attempt))
                print(
                    f"[Threads API] Ralat rangkaian; "
                    f"cuba semula dalam {wait}s."
                )
                time.sleep(wait)

        raise ThreadsAPIError("Permintaan Threads API gagal.")

    @staticmethod
    def _list_data(response, label):
        if not isinstance(response, dict):
            raise ThreadsAPIError(
                f"Respons {label} bukan objek JSON."
            )

        data = response.get("data")

        if not isinstance(data, list):
            raise ThreadsAPIError(
                f"Respons {label} tiada medan data berbentuk senarai."
            )

        return [
            item for item in data
            if isinstance(item, dict)
        ]

    def get_profile(self):
        return self._request(
            "GET",
            "me",
            {"fields": "id,username,name"}
        )

    def get_own_posts(self, limit=50):
        response = self._request(
            "GET",
            f"{self.user_id}/threads",
            {
                "fields": (
                    "id,text,permalink,timestamp,media_type,"
                    "link_attachment_url"
                ),
                "limit": max(1, min(int(limit), 100)),
            }
        )
        return self._list_data(response, "senarai post sendiri")

    def get_account_insight(self, metric, **period):
        response = self._request(
            "GET", f"{self.user_id}/threads_insights", {"metric": metric, **period}
        )
        rows = self._list_data(response, "insight akaun")
        return next((row for row in rows if row.get("name") == metric), None)

    def get_post_insights(self, post_id, metrics=None):
        if not str(post_id).isdigit():
            raise ThreadsAPIError("ID post tidak sah.")

        metric_names = metrics or (
            "views", "likes", "replies", "reposts", "quotes", "shares"
        )
        metric_names = [
            str(name).strip().lower()
            for name in metric_names
            if str(name).strip()
        ]
        if not metric_names:
            raise ValueError("Sekurang-kurangnya satu metrik diperlukan.")

        response = self._request(
            "GET",
            f"{post_id}/insights",
            {"metric": ",".join(metric_names)}
        )
        return self._list_data(response, "post insights")

    def get_account_insights(self, since=None, until=None):
        params = {
            "metric": (
                "views,likes,replies,reposts,quotes,clicks,"
                "followers_count"
            )
        }

        if since is not None:
            params["since"] = str(since)

        if until is not None:
            params["until"] = str(until)

        response = self._request(
            "GET",
            f"{self.user_id}/threads_insights",
            params
        )
        return self._list_data(response, "account insights")

    def keyword_search(
        self,
        keyword,
        limit=25,
        search_type="RECENT"
    ):
        keyword = (keyword or "").strip()

        if not keyword:
            raise ValueError("Keyword carian kosong.")

        response = self._request(
            "GET",
            "keyword_search",
            {
                "q": keyword,
                "search_type": search_type.upper(),
                "search_mode": "KEYWORD",
                "limit": max(1, min(int(limit), 100)),
                "fields": (
                    "id,text,media_type,permalink,timestamp,"
                    "username,has_replies,is_quote_post,is_reply"
                ),
            }
        )
        return self._list_data(response, "carian keyword")

    def get_post_replies(self, post_id, limit=50, max_pages=1):
        params = {
            "fields": "id,text,username,timestamp,permalink",
            "limit": max(1, min(int(limit), 100)),
        }
        rows = []
        cursors = set()
        for _ in range(max(1, int(max_pages))):
            response = self._request("GET", f"{post_id}/replies", params)
            rows.extend(self._list_data(response, "senarai replies"))
            paging = response.get("paging") or {}
            if not paging.get("next") or max_pages == 1:
                return rows
            after = (paging.get("cursors") or {}).get("after")
            if not after or after in cursors:
                raise ThreadsAPIError("Pagination replies incomplete: cursor unavailable or repeated.")
            cursors.add(after)
            params["after"] = after
        # Keep successfully retrieved comments visible; surface the coverage limit.
        print(f"::warning::Reply page limit reached for post {post_id}; coverage incomplete.")
        return rows

    def create_text_post(self, text, topic_tag=None):
        text = (text or "").strip()

        if not text:
            raise ValueError("Teks post kosong.")

        if len(text.encode("utf-8")) > 500:
            raise ValueError("Post melebihi had 500 aksara UTF-8.")

        params = {
            "media_type": "TEXT",
            "text": text,
        }

        if topic_tag:
            topic_tag = str(topic_tag).strip()
            if not 1 <= len(topic_tag) <= 50:
                raise ValueError("Tag topik mesti antara 1 hingga 50 aksara.")
            if "." in topic_tag or "&" in topic_tag:
                raise ValueError("Tag topik tidak boleh mengandungi titik atau ampersand.")
            params["topic_tag"] = topic_tag

        container = self._request(
            "POST",
            f"{self.user_id}/threads",
            params
        )

        creation_id = container.get("id")

        if not creation_id:
            raise ThreadsAPIError(
                f"Threads tidak memberikan creation ID: {container}"
            )

        time.sleep(5)

        published = self._request(
            "POST",
            f"{self.user_id}/threads_publish",
            {"creation_id": creation_id}
        )

        post_id = published.get("id")

        if not post_id:
            raise ThreadsAPIError(
                f"Threads tidak memberikan publish ID: {published}"
            )

        return post_id

    def create_image_post(self, text, image_url, topic_tag=None):
        """Publish a reviewed affiliate hook after Meta finishes processing it."""
        text = (text or "").strip()
        if not text or len(text.encode("utf-8")) > 500:
            raise ValueError("Teks post gambar tidak sah.")
        if not is_approved_hook_url(image_url):
            raise ValueError("Gambar affiliate belum diluluskan.")
        profile = self.get_profile()
        if str(profile.get("username", "")).strip().lstrip("@").casefold() != "qalesyanawra":
            raise ThreadsAPIError("Akaun bukan Qalesya; penerbitan gambar dibatalkan.")
        params = {"media_type": "IMAGE", "image_url": image_url, "text": text,
                  "alt_text": "Ilustrasi situasi harian berkaitan produk."}
        if topic_tag:
            tag = str(topic_tag).strip()
            if not 1 <= len(tag) <= 50 or "." in tag or "&" in tag:
                raise ValueError("Tag topik tidak sah.")
            params["topic_tag"] = tag
        container = self._request("POST", f"{self.user_id}/threads", params)
        creation_id = container.get("id")
        if not creation_id:
            raise ThreadsAPIError("Container gambar tiada ID.")
        for _ in range(12):
            time.sleep(5)
            status = self._request("GET", str(creation_id), {"fields": "status,error_message"})
            if status.get("status") == "FINISHED":
                break
            if status.get("status") in ("ERROR", "EXPIRED", "PUBLISHED"):
                raise ThreadsAPIError("Container gambar tidak boleh diterbitkan: " + str(status.get("status")))
        else:
            raise ThreadsAPIError("Gambar belum selesai diproses; tiada post dihantar.")
        published = self._request("POST", f"{self.user_id}/threads_publish", {"creation_id": creation_id})
        if not published.get("id"):
            raise ThreadsAPIError("Threads tidak mengesahkan penerbitan gambar.")
        return published["id"]

    def create_reply(self, reply_to_id, text):
        """Publish a reply directly to the supplied post or comment ID."""
        reply_to_id = str(reply_to_id or "").strip()
        text = (text or "").strip()

        if not reply_to_id or not text:
            raise ValueError("ID sasaran balasan dan teks diperlukan.")

        if len(text) > 500:
            raise ValueError("Balasan melebihi had 500 aksara.")

        container = self._request(
            "POST",
            f"{self.user_id}/threads",
            {
                "media_type": "TEXT",
                "text": text,
                "reply_to_id": reply_to_id,
            }
        )

        creation_id = container.get("id")

        if not creation_id:
            raise ThreadsAPIError(
                f"Container balasan tiada ID: {container}"
            )

        time.sleep(5)

        published = self._request(
            "POST",
            f"{self.user_id}/threads_publish",
            {"creation_id": creation_id}
        )

        if not published.get("id"):
            raise ThreadsAPIError(
                f"Threads tidak mengesahkan penerbitan balasan: {published}"
            )

        return published
