
import os
import json
import random
import time
import sys
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

BASE_URL = "https://graph.threads.net/v1.0"


def fail(message):
    print(f"RALAT: {message}")
    sys.exit(1)


def api_post(endpoint, data, token):
    url = f"{BASE_URL}/{endpoint}"

    encoded_data = urllib.parse.urlencode(data).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=encoded_data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))

    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        body = body.replace(token, "***")
        fail(f"HTTP {error.code}: {body}")

    except urllib.error.URLError:
        fail("Gagal menyambung ke Threads API.")

    except Exception as error:
        fail(str(error).replace(token, "***"))


def main():
    token = os.environ.get("THREADS_TOKEN", "").strip()
    user_id = os.environ.get("THREADS_USER_ID", "").strip()

    # Semak token tanpa mengehadkan awalan
    if not token:
        fail("THREADS_TOKEN belum dimasukkan.")

    if any(c.isspace() or c in "\"'{}" for c in token):
        fail("THREADS_TOKEN tidak sah. Masukkan token sahaja tanpa Bearer, petikan atau JSON.")

    # Semak User ID
    if not user_id or not user_id.isascii() or not user_id.isdigit():
        fail("THREADS_USER_ID mesti mengandungi nombor sahaja.")

    print("Semakan GitHub Secrets berjaya.")

    # Baca database posting
    file_path = Path(__file__).resolve().parent / "posts.txt"

    if not file_path.exists():
        fail("Fail posts.txt tidak dijumpai.")

    content = file_path.read_text(encoding="utf-8-sig")

    posts = [
        post.strip()
        for post in content.split("---")
        if post.strip() and len(post.strip()) <= 500
    ]

    if not posts:
        fail("Tiada posting sah dalam posts.txt. Had maksimum 500 aksara.")

    # Pilih posting secara rawak
    post_text = random.choice(posts)

    print("Posting dipilih.")
    print(f"Jumlah aksara: {len(post_text)}")
    print("Mencipta Threads container...")

    # Langkah 1: Create container
    result = api_post(
        f"{user_id}/threads",
        {
            "media_type": "TEXT",
            "text": post_text
        },
        token
    )

    creation_id = result.get("id")

    if not creation_id:
        fail("Threads API tidak memberikan creation ID.")

    print("Container berjaya dicipta.")
    print("Menunggu 10 saat...")

    time.sleep(10)

    # Langkah 2: Publish
    print("Menerbitkan posting...")

    published = api_post(
        f"{user_id}/threads_publish",
        {
            "creation_id": creation_id
        },
        token
    )

    post_id = published.get("id")

    if not post_id:
        fail("Posting gagal diterbitkan.")

    print("==============================")
    print("BERJAYA: Posting diterbitkan!")
    print(f"Post ID: {post_id}")
    print("==============================")


if __name__ == "__main__":
    main()
