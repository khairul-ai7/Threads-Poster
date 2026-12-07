
import csv
import json
import math
import os
import random
import re
import sys
import time
import urllib.request
import urllib.error

from pathlib import Path
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from urllib.parse import urlsplit


# =========================================================
# THREADS AI AUTOPILOT V6
# Sasaran: 5 affiliate + 3 community sehari
# =========================================================

THREADS = "https://graph.threads.net"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    + GEMINI_MODEL + ":generateContent"
)

ACCOUNT = "qalesyanawra"
DATABASE = Path(__file__).with_name("products.csv")
STATE_FILE = Path(__file__).with_name("post_state.json")

TARGET_AFFILIATE = 5
TARGET_COMMUNITY = 3
DAILY_TARGET = TARGET_AFFILIATE + TARGET_COMMUNITY

MY_TZ = timezone(timedelta(hours=8))


# =========================================================
# SETTINGS
# =========================================================

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

# Perlindungan tambahan. Posting sebenar hanya dibenarkan
# jika DRY_RUN=false DAN ENABLE_AUTO_POST=true.
ENABLE_AUTO_POST = (
    os.getenv("ENABLE_AUTO_POST", "false").lower() == "true"
)

PREVIEW_MODE = DRY_RUN or not ENABLE_AUTO_POST


# =========================================================
# API REQUEST WITH RETRY
# =========================================================

def request(url, headers, data=None, retries=3, timeout=120):
    body = None

    if data is not None:
        body = json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers=headers,
        method="GET" if data is None else "POST"
    )

    retry_codes = (429, 500, 502, 503, 504)

    for attempt in range(retries):
        try:
            with urllib.request.urlopen(
                req,
                timeout=timeout
            ) as response:
                return json.loads(
                    response.read().decode("utf-8")
                )

        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(
                "utf-8",
                errors="replace"
            )

            if exc.code not in retry_codes:
                raise RuntimeError(
                    f"HTTP {exc.code}: {detail[:1000]}"
                ) from None

            print(
                f"HTTP {exc.code}: cubaan "
                f"{attempt + 1}/{retries}"
            )

            if attempt == retries - 1:
                raise RuntimeError(
                    f"API gagal selepas {retries} cubaan: "
                    f"HTTP {exc.code}"
                ) from None

            time.sleep(5 * (attempt + 1))

        except (
            TimeoutError,
            urllib.error.URLError,
            ConnectionError
        ) as exc:
            print(
                f"Ralat sambungan: cubaan "
                f"{attempt + 1}/{retries}"
            )

            if attempt == retries - 1:
                raise RuntimeError(
                    f"Sambungan gagal: {exc}"
                ) from None

            time.sleep(5 * (attempt + 1))

    raise RuntimeError("API request gagal.")


def threads(endpoint, token, data=None):
    return request(
        f"{THREADS}/{endpoint}",
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8"
        },
        data
    )


# =========================================================
# DAILY STATE
# =========================================================

def today_string():
    return datetime.now(MY_TZ).strftime("%Y-%m-%d")


def load_state():
    today = today_string()

    try:
        state = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        state = {}

    if state.get("date") != today:
        state = {
            "date": today,
            "published": {
                "affiliate": 0,
                "community": 0
            },
            "preview": {
                "affiliate": 0,
                "community": 0
            },
            "used_products": {
                "affiliate": [],
                "community": []
            }
        }

    for group in ("published", "preview"):
        if not isinstance(state.get(group), dict):
            state[group] = {}

        state[group].setdefault("affiliate", 0)
        state[group].setdefault("community", 0)

    if not isinstance(state.get("used_products"), dict):
        state["used_products"] = {}

    state["used_products"].setdefault("affiliate", [])
    state["used_products"].setdefault("community", [])

    return state


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(
            state,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


# =========================================================
# DAILY POST PLANNER
# =========================================================

def choose_mode(state):
    group = "preview" if PREVIEW_MODE else "published"
    counts = state[group]

    affiliate_count = int(counts.get("affiliate", 0))
    community_count = int(counts.get("community", 0))

    if affiliate_count >= TARGET_AFFILIATE:
        if community_count >= TARGET_COMMUNITY:
            return None
        return "community"

    if community_count >= TARGET_COMMUNITY:
        return "affiliate"

    # Pilih kategori yang mempunyai kadar kemajuan lebih rendah.
    # Hasilnya mengagihkan 5 affiliate dan 3 komuniti.
    affiliate_progress = affiliate_count / TARGET_AFFILIATE
    community_progress = community_count / TARGET_COMMUNITY

    if affiliate_progress <= community_progress:
        return "affiliate"

    return "community"


def record_slot(state, mode, product_link=None):
    group = "preview" if PREVIEW_MODE else "published"

    state[group][mode] += 1

    if product_link:
        used = state["used_products"]["affiliate"]

        if product_link not in used:
            used.append(product_link)

        state["used_products"]["affiliate"] = used[-100:]


# =========================================================
# PRODUCT DATABASE
# =========================================================

def load_products():
    products = []

    if not DATABASE.exists():
        raise RuntimeError("products.csv tidak dijumpai.")

    with DATABASE.open(
        encoding="utf-8-sig",
        newline=""
    ) as file:
        reader = csv.DictReader(file)

        required = [
            "Review Status",
            "Offer Link",
            "Sales Minimum",
            "Sales Value Proxy MYR",
            "Commission Rate",
            "Price",
            "Item Id",
            "Item Name"
        ]

        if not reader.fieldnames:
            raise RuntimeError("products.csv kosong.")

        missing = [
            field for field in required
            if field not in reader.fieldnames
        ]

        if missing:
            raise RuntimeError(
                "Kolum products.csv tiada: "
                + ", ".join(missing)
            )

        for row in reader:
            if row["Review Status"].strip().upper() != "CANDIDATE":
                continue

            link = row["Offer Link"].strip()
            parsed = urlsplit(link)

            if (
                parsed.scheme != "https"
                or parsed.netloc.lower() != "s.shopee.com.my"
                or not parsed.path.strip("/")
            ):
                continue

            try:
                sales = int(row["Sales Minimum"])
                value = float(row["Sales Value Proxy MYR"])
                rate = float(
                    row["Commission Rate"].strip().rstrip("%")
                )
                price = float(row["Price"])
            except (ValueError, TypeError, AttributeError):
                continue

            if not all(
                math.isfinite(x)
                for x in (value, rate, price)
            ):
                continue

            if (
                sales <= 0
                or value <= 0
                or price <= 0
                or not 0 < rate <= 100
            ):
                continue

            name = row["Item Name"].strip()

            if not name:
                continue

            products.append({
                "id": row["Item Id"],
                "name": name,
                "link": link,
                "sales": sales,
                "value": value,
                "rate": rate,
                "price": price
            })

    return products


def choose_product(products, used_links, recent):
    eligible = [
        product for product in products
        if product["link"] not in used_links
        and product["link"] not in recent
    ]

    if not eligible:
        eligible = [
            product for product in products
            if product["link"] not in used_links
        ]

    if not eligible:
        return None

    max_value = max(p["value"] for p in eligible)
    max_sales = max(p["sales"] for p in eligible)
    max_rate = max(p["rate"] for p in eligible)

    for product in eligible:
        product["score"] = (
            0.60 * math.log1p(product["value"])
            / math.log1p(max_value)
            + 0.25 * math.log1p(product["sales"])
            / math.log1p(max_sales)
            + 0.15 * product["rate"] / max_rate
        )

    top = sorted(
        eligible,
        key=lambda item: item["score"],
        reverse=True
    )[:10]

    return random.choices(
        top,
        weights=[max(p["score"], 0.01) ** 3 for p in top],
        k=1
    )[0]


# =========================================================
# CONTENT STRATEGY
# =========================================================

STRATEGIES = [
    "Soalan santai yang pembaca mudah jawab",
    "Pemerhatian relatable tentang kehidupan harian",
    "Tip praktikal yang boleh terus digunakan",
    "Product discovery dengan sudut kegunaan spesifik",
    "Pilihan A atau B mengikut keperluan",
    "Humor ringan yang sesuai dengan pembaca Malaysia",
    "Checklist mini dengan satu perkara penting",
    "Hook ringkas yang menarik perhatian tanpa clickbait"
]

COMMUNITY_TOPICS = [
    "Tip semak variasi produk sebelum checkout",
    "Bajet membeli-belah keluarga",
    "Kebiasaan membeli-belah online",
    "Tip menyusun barangan rumah",
    "Pilihan praktikal untuk kegunaan harian",
    "Tip membaca label produk kecantikan",
    "Perbezaan keperluan dan kehendak",
    "Cara membandingkan kos penghantaran",
    "Pengalaman umum menggunakan platform online",
    "Perkara yang patut disemak sebelum membeli"
]


def normalize(text):
    return " ".join(
        re.findall(r"\w+", text.casefold())
    )


def hook(text):
    return next(
        (
            line.strip()
            for line in text.splitlines()
            if line.strip()
        ),
        ""
    )


def validate_caption(caption, recent, limit):
    if not 20 <= len(caption) <= limit:
        return (
            f"Caption {len(caption)} aksara; "
            f"had 20–{limit}."
        )

    forbidden = (
        r"https?://|www\.|[\[\]{}]|```|#|\*\*|"
        r"\b(?:aku|saya|kami|I)\b|"
        r"\b(?:confirm|terbukti|jamin|guaranteed|"
        r"testimoni|stok\s*(?:hampir\s*)?habis|"
        r"termurah|diskaun|viral)\b"
    )

    if re.search(forbidden, caption, re.I):
        return "Caption mengandungi dakwaan atau format terlarang."

    health_claim = (
        r"\b(?:hilang(?:kan)?|hapus(?:kan)?|merawat|"
        r"menyembuh(?:kan)?|memutih(?:kan)?|"
        r"cerah(?:kan)?|mencegah)\b.{0,35}"
        r"\b(?:jerawat|parut|pigmentasi|kedutan|"
        r"kulit|blackhead|eczema|ekzema)\b"
    )

    if re.search(health_claim, caption, re.I):
        return "Dakwaan kesan kesihatan atau kulit tidak disahkan."

    if caption.count("\n\n") > 5:
        return "Format caption terlalu panjang."

    if caption.startswith(('"', "“", "'")):
        return "Caption bermula dengan tanda petikan."

    current = normalize(hook(caption))

    for old in recent:
        old_hook = normalize(hook(old))

        if not old_hook:
            continue

        similarity = SequenceMatcher(
            None,
            current,
            old_hook
        ).ratio()

        if current == old_hook or similarity >= 0.82:
            return "Hook terlalu serupa dengan posting terdahulu."

    return None


# =========================================================
# THREADS HISTORY
# =========================================================

def recent_posts(token):
    result = threads(
        "me/threads?fields=id,text,link_attachment_url,timestamp&limit=50",
        token
    )

    if not isinstance(result.get("data"), list):
        raise RuntimeError(
            "Gagal membaca sejarah Threads. Posting dibatalkan."
        )

    return [
        item for item in result["data"]
        if isinstance(item, dict)
    ]


# =========================================================
# OPTIONAL ACCOUNT INSIGHTS
# =========================================================

def read_data(endpoint, token, label):
    try:
        result = threads(endpoint, token)
        rows = result.get("data")

        if not isinstance(rows, list):
            raise RuntimeError("Respons tiada senarai data.")

        print(f"{label}: OK ({len(rows)} rekod).")

        return [
            row for row in rows
            if isinstance(row, dict)
        ]

    except Exception as exc:
        print(f"{label}: tidak tersedia ({exc}).")
        return None


def metrics(rows):
    result = {}

    for item in rows or []:
        values = item.get("values") or []

        value = None

        if values and isinstance(values[-1], dict):
            value = values[-1].get("value")

        if value is None and isinstance(
            item.get("total_value"),
            dict
        ):
            value = item["total_value"].get("value")

        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value >= 0
        ):
            result[item.get("name")] = value

    return result


def inspect_own_performance(token, rows):
    # Insights hanya untuk akaun sendiri.
    # Jika endpoint tidak disokong, sistem teruskan tanpa insights.

    account_data = read_data(
        "me/threads_insights?metric=views,likes,replies,reposts,quotes",
        token,
        "Account insights"
    )

    if account_data is not None:
        print(
            "Metrik akaun:",
            json.dumps(metrics(account_data))
        )

    good_hooks = []

    for row in rows[:5]:
        post_id = str(row.get("id", ""))

        if not post_id.isascii() or not post_id.isdigit():
            continue

        data = read_data(
            f"{post_id}/insights?metric=views,likes,replies,reposts,quotes",
            token,
            "Post insights"
        )

        if data is None:
            continue

        values = metrics(data)
        views = values.get("views", 0)

        if (
            views >= 30
            and all(
                key in values
                for key in ("likes", "replies", "reposts", "quotes")
            )
        ):
            engagement = sum(
                values[key]
                for key in ("likes", "replies", "reposts", "quotes")
            ) / views

            good_hooks.append((
                engagement,
                hook(row.get("text") or "")[:140]
            ))

    good_hooks.sort(
        key=lambda item: item[0],
        reverse=True
    )

    return [
        item[1]
        for item in good_hooks[:2]
        if item[1]
    ]


# =========================================================
# GEMINI CONTENT GENERATION
# =========================================================

def generate(product, key, recent, successful_hooks=()):
    affiliate = product is not None

    strategy = random.choice(STRATEGIES)

    if affiliate:
        suffix = (
            "\n\nDapatkan Disini: "
            + product["link"]
            + "\n\nPautan affiliate. Akaun ini mungkin "
            "menerima komisen tanpa kos tambahan kepada anda."
        )
    else:
        suffix = ""

    limit = 500 - len(suffix)

    if limit < 20:
        raise RuntimeError(
            "Link dan disclosure terlalu panjang."
        )

    previous = [
        hook(item)[:110]
        for item in recent[:20]
        if hook(item)
    ]

    if affiliate:
        topic = product["name"]

        mode_instruction = (
            "AFFILIATE: sebut nama produk secara relevan. "
            "Terangkan sudut kegunaan secara umum berdasarkan "
            "nama produk sahaja. Jangan reka ciri atau manfaat. "
            "CTA membeli tidak perlu dimasukkan kerana sistem "
            "akan menambah CTA dan disclosure secara automatik."
        )
    else:
        topic = random.choice(COMMUNITY_TOPICS)

        mode_instruction = (
            "KOMUNITI: hasilkan perkongsian berguna atau "
            "soalan tulen. Tiada jualan, tiada produk khusus, "
            "tiada CTA membeli dan tiada link."
        )

    local = datetime.now(MY_TZ)

    time_context = (
        "pagi" if local.hour < 12
        else "tengah hari/petang" if local.hour < 19
        else "malam"
    )

    prompt = f"""
Anda pengurus editorial Threads untuk akaun @qalesyanawra.

Gaya penulisan:
- Bahasa Melayu harian Malaysia.
- Santai, mesra, natural dan bijak.
- Bunyi seperti pengguna Threads sebenar.
- Bukan gaya artikel atau iklan keras.
- Boleh campur English jika natural.
- Jangan paksa penggunaan perkataan weh atau korang.

MOD: {mode_instruction}

Strategi: {strategy}
Konteks masa Malaysia: {time_context}

Tulis satu posting Threads sahaja.

Syarat:
1. Sasaran 80 hingga 200 aksara jika sesuai.
2. Had maksimum mutlak {limit} aksara.
3. Berikan satu idea, tip atau sudut perbualan yang berguna.
4. Jangan setiap post berbentuk soalan.
5. Jangan reka harga, rating, stok, jualan, testimoni atau pengalaman.
6. Jangan berpura-pura pernah membeli atau mencuba produk.
7. Jangan dakwa produk menyembuhkan masalah kesihatan.
8. Jangan masukkan link, hashtag, disclosure atau Markdown.
9. Jangan tulis tajuk atau penerangan AI.
10. Jangan salin hook lama.
11. Jangan gunakan kata ganti aku, saya, kami atau I.
12. Jangan sebut trend semasa tanpa bukti.

Contoh nada:
"Kalau beli organizer, ukur laci dulu.
Cantik macam mana pun, kalau tak muat memang rugi."

DATA TOPIK:
{json.dumps(topic, ensure_ascii=False)}

HOOK LAMA:
{json.dumps(previous, ensure_ascii=False)}

HOOK PRESTASI AKAUN SENDIRI:
{json.dumps(successful_hooks, ensure_ascii=False)}

Hook prestasi hanya inspirasi nada. Jangan salin.

Keluarkan teks posting sahaja.
"""

    reason = ""
    previous_caption = ""

    for attempt in range(4):
        retry_prompt = prompt

        if reason:
            retry_prompt += f"""

Tulis semula kerana caption sebelum ini ditolak:
{reason}

Caption terdahulu sebagai data sahaja:
{json.dumps(previous_caption, ensure_ascii=False)}

Pastikan caption baru mematuhi semua syarat.
"""

        response = request(
            GEMINI_URL,
            {
                "x-goog-api-key": key,
                "Content-Type": "application/json"
            },
            {
                "contents": [{
                    "parts": [{
                        "text": retry_prompt
                    }]
                }],
                "generationConfig": {
                    "temperature": 0.8,
                    "maxOutputTokens": 1024
                }
            }
        )

        candidates = response.get("candidates", [])

        if (
            not candidates
            or candidates[0].get("finishReason") != "STOP"
        ):
            reason = "Respons Gemini tidak lengkap."
        else:
            parts = (
                candidates[0]
                .get("content", {})
                .get("parts", [])
            )

            caption = "\n".join(
                part.get("text", "")
                for part in parts
                if not part.get("thought")
            ).strip()

            previous_caption = caption

            reason = validate_caption(
                caption,
                recent,
                limit
            )

            print(
                f"Panjang caption: {len(caption)}/{limit}"
            )

            if reason is None:
                final_text = caption + suffix

                if len(final_text) > 500:
                    reason = "Jumlah aksara melebihi had Threads."
                else:
                    print(
                        f"Quality check lulus "
                        f"(cubaan {attempt + 1})."
                    )
                    return final_text

        print(
            f"Caption ditolak "
            f"(cubaan {attempt + 1}): {reason}"
        )

    raise RuntimeError(
        "Empat cubaan gagal quality check. Tiada posting dibuat."
    )


# =========================================================
# THREADS PUBLISH
# =========================================================

def publish_post(token, text):
    container = threads(
        "me/threads",
        token,
        {
            "media_type": "TEXT",
            "text": text
        }
    )

    creation_id = container.get("id")

    if not creation_id:
        raise RuntimeError(
            "Threads tidak memberikan Creation ID."
        )

    time.sleep(10)

    published = threads(
        "me/threads_publish",
        token,
        {
            "creation_id": creation_id
        }
    )

    post_id = published.get("id")

    if not post_id:
        raise RuntimeError(
            "Threads tidak memberikan Publish ID."
        )

    return post_id


# =========================================================
# MAIN
# =========================================================

def main():
    token = os.getenv("THREADS_TOKEN", "").strip()
    key = os.getenv("GEMINI_API_KEY", "").strip()

    if not token or not key:
        raise RuntimeError(
            "THREADS_TOKEN atau GEMINI_API_KEY tiada."
        )

    if any(
        char.isspace() or char in "\"'{}"
        for char in token + key
    ):
        raise RuntimeError(
            "Semak format GitHub Secrets."
        )

    print("THREADS AI AUTOPILOT V6")
    print("Akaun:", ACCOUNT)
    print("Tarikh Malaysia:", today_string())
    print("DRY_RUN:", DRY_RUN)
    print("ENABLE_AUTO_POST:", ENABLE_AUTO_POST)
    print("PREVIEW_MODE:", PREVIEW_MODE)

    profile = threads(
        "me?fields=id,username",
        token
    )

    if (
        not profile.get("id")
        or profile.get("username", "").lower() != ACCOUNT
    ):
        raise RuntimeError(
            "Token bukan milik akaun sasaran."
        )

    state = load_state()

    group = "preview" if PREVIEW_MODE else "published"

    print(
        "Rekod hari ini:",
        json.dumps(state[group])
    )

    mode = choose_mode(state)

    if mode is None:
        print(
            "SASARAN HARIAN SELESAI: "
            "5 affiliate + 3 komuniti."
        )
        return

    products = load_products()

    print("Produk layak:", len(products))

    if not products and mode == "affiliate":
        raise RuntimeError(
            "Tiada produk affiliate yang layak."
        )

    rows = recent_posts(token)

    recent = [
        (row.get("text") or "")
        + "\n"
        + (row.get("link_attachment_url") or "")
        for row in rows
    ]

    recent_links = set()

    for item in recent:
        for match in re.findall(
            r"https://s\.shopee\.com\.my/[^\s]+",
            item
        ):
            recent_links.add(match.rstrip(".,)"))

    print("Mod posting:", mode.upper())

    product = None

    if mode == "affiliate":
        used_links = set(
            state["used_products"]["affiliate"]
        )

        product = choose_product(
            products,
            used_links,
            recent_links
        )

        if product is None:
            raise RuntimeError(
                "Tiada produk affiliate yang boleh dipilih."
            )

        print(
            "Produk dipilih:",
            product["id"],
            "| skor:",
            round(product["score"], 3)
        )

    successful_hooks = inspect_own_performance(
        token,
        rows
    )

    text = generate(
        product,
        key,
        recent,
        successful_hooks
    )

    if len(text) > 500:
        raise RuntimeError(
            "Posting melebihi 500 aksara."
        )

    print("\n========== PREVIEW CONTENT ==========")
    print(text)
    print("=====================================")

    if PREVIEW_MODE:
        record_slot(
            state,
            mode,
            product["link"] if product else None
        )

        save_state(state)

        print(
            "\nPREVIEW SAHAJA. Tiada posting dihantar."
        )

        print(
            "Preview slot:",
            json.dumps(state["preview"])
        )

        print(
            "Nota: preview dan posting sebenar "
            "menggunakan kiraan yang berasingan."
        )

        return

    post_id = publish_post(token, text)

    record_slot(
        state,
        mode,
        product["link"] if product else None
    )

    save_state(state)

    print("\nPOST BERJAYA!")
    print("Post ID:", post_id)
    print("Mod:", mode)
    print(
        "Jumlah hari ini:",
        json.dumps(state["published"])
    )


if __name__ == "__main__":
    try:
        main()

    except Exception as exc:
        message = str(exc)

        for name in (
            "THREADS_TOKEN",
            "GEMINI_API_KEY",
            "THREADS_USER_ID"
        ):
            secret = os.getenv(name, "").strip()

            if secret:
                message = message.replace(
                    secret,
                    "***"
                )

        print("RALAT:", message)
        sys.exit(1)
