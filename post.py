
import os
import json
import random
import time
import sys
import re
import urllib.request
import urllib.error
from pathlib import Path

THREADS_URL = "https://graph.threads.net"

GEMINI_URL = (
    "https://generativelanguage.googleapis.com"
    "/v1beta/models/gemini-3.1-flash-lite:generateContent"
)

MASTER_PROMPT = """
Anda ialah pakar Shopee Affiliate Malaysia,
professional copywriter, content creator,
marketing strategist dan pakar psikologi pembeli.

Anda menguruskan content Threads @qalesyanawra.

MATLAMAT:
- Membina kepercayaan pembaca.
- Meningkatkan followers secara organik.
- Meningkatkan engagement dan conversion.
- Menulis seperti affiliate marketer profesional.

GAYA PENULISAN:
- Bahasa Melayu Malaysia yang natural.
- Santai, kreatif, mesra dan relatable.
- Gunakan slang Malaysia apabila sesuai.
- Jangan terlalu formal atau seperti robot.
- Jangan terlalu mendesak orang membeli.
- Gunakan hook yang menarik.
- Gunakan perenggan pendek.
- Pelbagaikan struktur ayat.

PERATURAN:
- Jangan reka harga, rating atau diskaun.
- Jangan reka pengalaman peribadi.
- Jangan reka testimoni.
- Jangan reka produk atau link affiliate.
- Jangan gunakan placeholder.
- Jangan membuat dakwaan palsu.
- Jangan mendakwa stok hampir habis.
- Jangan gunakan hashtag berlebihan.
- Jangan gunakan emoji berlebihan.
- Jangan sertakan link kerana data produk
  belum disambungkan.

FORMAT OUTPUT:
- Satu posting Threads sahaja.
- Maksimum 450 aksara.
- Teks biasa tanpa Markdown.
- Tiada tajuk atau penerangan AI.
- Output bersedia untuk diterbitkan.
"""

STRATEGIES = [
    "Storytelling tanpa pengalaman rekaan",
    "Soft selling",
    "Curiosity hook",
    "Problem and solution",
    "Humor marketing",
    "Educational content",
    "Money-saving tips",
    "Relatable daily life",
    "Engagement question",
    "Shopping tips"
]

TOPICS = [
    "Tips membeli-belah Shopee",
    "Penjimatan wang",
    "Barangan rumah",
    "Kecantikan",
    "Fesyen wanita",
    "Keperluan ibu dan anak",
    "Peralatan dapur",
    "Pengurusan rumah",
    "Gaya hidup Malaysia",
    "Shopping online secara bijak"
]

FALLBACK_POSTS = [
    "Sebelum checkout barang Shopee, cuba "
    "bandingkan harga termasuk kos penghantaran. "
    "Kadang-kadang barang murah belum tentu "
    "paling berbaloi.",

    "Korang jenis terus checkout atau simpan "
    "dalam cart dulu sampai betul-betul yakin? 😂",

    "Tips shopping: baca review 1 hingga 3 bintang "
    "juga, bukan review 5 bintang sahaja. "
    "Senang nak tahu kekurangan produk."
]


def fail(message):
    print(f"RALAT: {message}")
    sys.exit(1)


def request_api(url, headers, data=None):
    body = None
    method = "GET"

    if data is not None:
        body = json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")

        method = "POST"

    request = urllib.request.Request(
        url,
        data=body,
        headers=headers,
        method=method
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=90
        ) as response:
            return json.loads(
                response.read().decode("utf-8")
            )

    except urllib.error.HTTPError as error:
        detail = error.read().decode(
            "utf-8",
            errors="replace"
        )

        for name in [
            "THREADS_TOKEN",
            "GEMINI_API_KEY"
        ]:
            secret = os.environ.get(name, "")

            if secret:
                detail = detail.replace(
                    secret,
                    "***"
                )

        raise RuntimeError(
            f"HTTP {error.code}: {detail}"
        ) from None

    except urllib.error.URLError:
        raise RuntimeError(
            "Sambungan API gagal."
        ) from None


def valid_post(text):
    return (
        bool(text.strip())
        and len(text) <= 500
        and not re.search(
            r"https?://|www\.|\[|\]|```",
            text,
            re.IGNORECASE
        )
    )


def fallback_post():
    print("Menggunakan content backup.")

    path = Path(__file__).resolve().parent / "posts.txt"

    if path.exists():
        posts = [
            post.strip()
            for post in path.read_text(
                encoding="utf-8-sig"
            ).split("---")
            if valid_post(post)
        ]

        if posts:
            return random.choice(posts)

    return random.choice(FALLBACK_POSTS)


def generate_content(api_key):
    strategy = random.choice(STRATEGIES)
    topic = random.choice(TOPICS)

    print(f"Strategi AI: {strategy}")
    print(f"Topik: {topic}")

    prompt = (
        MASTER_PROMPT
        + f"\nStrategi: {strategy}"
        + f"\nTopik: {topic}"
        + "\nHasilkan satu posting sekarang."
    )

    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json"
    }

    data = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.9,
            "maxOutputTokens": 1024
        }
    }

    result = request_api(
        GEMINI_URL,
        headers,
        data
    )

    candidates = result.get("candidates", [])

    if not candidates:
        raise RuntimeError(
            "Gemini tidak menghasilkan content."
        )

    candidate = candidates[0]

    if candidate.get("finishReason") != "STOP":
        raise RuntimeError(
            "Respons Gemini tidak lengkap."
        )

    parts = candidate.get(
        "content", {}
    ).get("parts", [])

    text = "\n".join(
        part.get("text", "")
        for part in parts
        if not part.get("thought", False)
    ).strip()

    if not valid_post(text):
        raise RuntimeError(
            "Content AI gagal semakan format."
        )

    print("Content Gemini berjaya dihasilkan.")

    return text


def threads_request(endpoint, token, data=None):
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": (
            "application/json; charset=utf-8"
        )
    }

    return request_api(
        f"{THREADS_URL}/{endpoint}",
        headers,
        data
    )


def main():
    token = os.environ.get(
        "THREADS_TOKEN", ""
    ).strip()

    gemini_key = os.environ.get(
        "GEMINI_API_KEY", ""
    ).strip()

    if not token:
        fail("THREADS_TOKEN belum dimasukkan.")

    if not gemini_key:
        fail("GEMINI_API_KEY belum disambungkan.")

    try:
        profile = threads_request(
            "me?fields=id,username",
            token
        )
    except RuntimeError as error:
        fail(str(error))

    username = profile.get("username", "")

    if not profile.get("id"):
        fail("Gagal mendapatkan profil Threads.")

    if username.lower() != "qalesyanawra":
        fail("Token bukan milik akaun sasaran.")

    print(f"Akaun: @{username}")

    try:
        post_text = generate_content(gemini_key)

    except Exception as error:
        print(
            "AMARAN: Gemini gagal.",
            str(error).replace(gemini_key, "***")
        )

        post_text = fallback_post()

    print("==============================")
    print("CONTENT POSTING:")
    print(post_text)
    print(f"Jumlah aksara: {len(post_text)}")
    print("==============================")

    try:
        container = threads_request(
            "me/threads",
            token,
            {
                "media_type": "TEXT",
                "text": post_text
            }
        )

        creation_id = container.get("id")

        if not creation_id:
            fail("Creation ID tidak diterima.")

        print("Container berjaya dicipta.")

        time.sleep(10)

        published = threads_request(
            "me/threads_publish",
            token,
            {
                "creation_id": creation_id
            }
        )

        if not published.get("id"):
            fail("Posting gagal diterbitkan.")

        print("==============================")
        print("BERJAYA! AUTO POST COMPLETED")
        print(f"Akaun: @{username}")
        print(f"Post ID: {published['id']}")
        print("==============================")

    except RuntimeError as error:
        fail(str(error))


if __name__ == "__main__":
    main()
