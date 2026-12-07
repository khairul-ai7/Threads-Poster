
import os
import json
import random
import time
import sys
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

BASE_URL = "https://graph.threads.net"


def fail(message):
    print(f"RALAT: {message}")
    sys.exit(1)


def api_request(endpoint, token, data=None):
    url = f"{BASE_URL}/{endpoint}"

    body = None
    method = "GET"

    if data is not None:
        body = json.dumps(
            data, ensure_ascii=False
        ).encode("utf-8")
        method = "POST"

    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8"
        },
        method=method
    )

    try:
        with urllib.request.urlopen(
            request, timeout=60
        ) as response:
            return json.loads(
                response.read().decode("utf-8")
            )

    except urllib.error.HTTPError as error:
        detail = error.read().decode(
            "utf-8", errors="replace"
        )
        detail = detail.replace(token, "***")
        fail(f"HTTP {error.code}: {detail}")

    except Exception as error:
        fail(str(error).replace(token, "***"))


def main():
    token = os.environ.get(
        "THREADS_TOKEN", ""
    ).strip()

    if not token:
        fail("THREADS_TOKEN belum dimasukkan.")

    if any(
        c.isspace() or c in "\"'{}"
        for c in token
    ):
        fail("Format THREADS_TOKEN tidak sah.")

    print("Menyemak akaun Threads...")

    profile = api_request(
        "me?fields=id,username",
        token
    )

    username = profile.get("username")

    if not profile.get("id") or not username:
        fail("Gagal mendapatkan profil Threads.")

    print(f"Akaun disambungkan: @{username}")

    if username.lower() != "qalesyanawra":
        fail("Token bukan milik akaun Threads sasaran.")

    file_path = (
        Path(__file__).resolve().parent
        / "posts.txt"
    )

    if not file_path.exists():
        fail("Fail posts.txt tidak dijumpai.")

    content = file_path.read_text(
        encoding="utf-8-sig"
    )

    posts = [
        post.strip()
        for post in content.split("---")
        if post.strip()
        and len(post.strip()) <= 500
    ]

    if not posts:
        fail("Tiada posting yang sah.")

    post_text = random.choice(posts)

    print("Posting dipilih.")
    print(f"Jumlah aksara: {len(post_text)}")

    print("Mencipta Threads container...")

    result = api_request(
        "me/threads",
        token,
        {
            "media_type": "TEXT",
            "text": post_text
        }
    )

    creation_id = result.get("id")

    if not creation_id:
        fail("Creation ID tidak diterima.")

    print("Container berjaya dicipta.")
    print("Menunggu 10 saat...")

    time.sleep(10)

    print("Menerbitkan posting...")

    published = api_request(
        "me/threads_publish",
        token,
        {
            "creation_id": creation_id
        }
    )

    if not published.get("id"):
        fail("Posting gagal diterbitkan.")

    print("============================")
    print("BERJAYA! POSTING DITERBITKAN")
    print(f"Akaun: @{username}")
    print(f"Post ID: {published['id']}")
    print("============================")


if __name__ == "__main__":
    main()
