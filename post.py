"""Publish one random text post using the Threads API (Python 3.12, no pip)."""
import json
import os
from pathlib import Path
import random
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://graph.threads.net/v1.0"


def fail(message):
    print(f"RALAT: {message}", file=sys.stderr)
    raise SystemExit(1)


def redact(text, token):
    # Retain the complete error body except for any echoed credential.
    return text.replace(token, "[TOKEN DISOROK]") if token else text


def api_post(path, fields, token):
    request = Request(
        f"{BASE_URL}/{path}",
        data=urlencode(fields).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            status = response.status
            body = response.read().decode("utf-8", errors="replace")
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        fail(f"API {path.rsplit('/', 1)[-1]} HTTP {error.code}\n{redact(body, token)}")
    except (URLError, TimeoutError, OSError) as error:
        fail(f"Sambungan API gagal: {redact(str(error), token)}")
    try:
        result = json.loads(body)
    except json.JSONDecodeError:
        fail(f"API HTTP {status}: respons bukan JSON\n{redact(body, token)}")
    if not isinstance(result, dict) or "error" in result or not result.get("id"):
        fail(f"API HTTP {status}: tiada ID berjaya\n{redact(body, token)}")
    return result["id"]


def load_posts():
    try:
        raw = Path(__file__).with_name("posts.txt").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        fail(f"Tidak dapat membaca posts.txt: {error}")
    posts = [part.strip() for part in re.split(r"(?m)^\s*---[ \t]*$", raw) if part.strip()]
    if not posts:
        fail("posts.txt kosong. Asingkan setiap post dengan --- pada baris sendiri.")
    for index, post in enumerate(posts, 1):
        # Conservative limit: count UTF-16 units as well as Python characters.
        if len(post.encode("utf-16-le")) // 2 > 500:
            fail(f"Post #{index} melebihi had 500 aksara. Pendekkan dalam posts.txt.")
    return posts


def main():
    token = os.environ.get("THREADS_TOKEN", "").strip()
    user_id = os.environ.get("THREADS_USER_ID", "").strip()
    if not re.fullmatch(r"[0-9]+", user_id):
        fail("THREADS_USER_ID mesti nombor sahaja. Semak GitHub Actions Secrets.")
    if not token.startswith("THAA") or len(token) <= 4 or any(c.isspace() or c in '\"\'{}' for c in token):
        fail("THREADS_TOKEN mesti token penuh bermula THAA, tanpa Bearer, petikan atau JSON.")
    text = random.choice(load_posts())
    print("Mencipta container Threads...")
    creation_id = api_post(f"{user_id}/threads", {"media_type": "TEXT", "text": text}, token)
    print("Container berjaya. Menunggu 10 saat...")
    time.sleep(10)
    post_id = api_post(f"{user_id}/threads_publish", {"creation_id": creation_id}, token)
    print(f"BERJAYA: Post diterbitkan. ID: {post_id}")


if __name__ == "__main__":
    main()
