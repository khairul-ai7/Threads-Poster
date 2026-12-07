
from __future__ import annotations

import csv
import json
import math
import os
import random
import re
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from config import settings, live_posting_allowed
from ai_brain import AIBrain, GeminiError
from threads_api import ThreadsAPI, ThreadsAPIError
from memory import memory


VERSION = "V8-LIVE"
MY_TZ = timezone(timedelta(hours=8))

DATABASE = settings.database
STATE_FILE = settings.post_state_file

TARGET_AFFILIATE = settings.target_affiliate
TARGET_COMMUNITY = settings.target_community

AFFILIATE_CTA = "Dapatkan Disini:"
AFFILIATE_DISCLOSURE = (
    "Pautan affiliate. Akaun ini mungkin menerima "
    "komisen tanpa kos tambahan kepada anda."
)

COMMUNITY_TOPICS = [
    "Tip semak variasi produk sebelum checkout",
    "Bajet membeli-belah keluarga",
    "Kebiasaan membeli-belah online",
    "Tip menyusun barangan rumah",
    "Pilihan praktikal untuk kegunaan harian",
    "Perkara yang patut disemak sebelum membeli",
    "Cara membandingkan kos penghantaran",
    "Tip mengelakkan pembelian impulsif",
    "Barang rumah yang memudahkan rutin harian",
    "Cara memilih barang mengikut keperluan",
    "Pengalaman umum membeli-belah online",
    "Perkara kecil yang boleh menjimatkan masa",
]

STRATEGIES = [
    "Pemerhatian santai yang relatable",
    "Tip ringkas yang boleh terus digunakan",
    "Soalan yang menggalakkan perbualan sebenar",
    "Perbandingan dua pilihan",
    "Checklist mini",
    "Humor ringan yang sesuai untuk pembaca Malaysia",
    "Product discovery tanpa hard sell",
    "Pendapat seimbang tentang situasi harian",
]


def now_local():
    return datetime.now(MY_TZ)


def today_string():
    return now_local().strftime("%Y-%m-%d")


def safe_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_name = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".tmp",
        dir=str(path.parent),
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_name, path)

    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def load_state():
    today = today_string()

    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}

    if not isinstance(state, dict):
        state = {}

    if state.get("date") != today:
        state = {
            "date": today,
            "published": {
                "affiliate": 0,
                "community": 0,
            },
            "preview": {
                "affiliate": 0,
                "community": 0,
            },
            "used_products": {
                "affiliate": [],
                "community": [],
            },
            "published_ids": [],
        }

    for group in ("published", "preview"):
        if not isinstance(state.get(group), dict):
            state[group] = {}

        state[group]["affiliate"] = safe_int(
            state[group].get("affiliate")
        )
        state[group]["community"] = safe_int(
            state[group].get("community")
        )

    if not isinstance(state.get("used_products"), dict):
        state["used_products"] = {}

    for category in ("affiliate", "community"):
        if not isinstance(
            state["used_products"].get(category), list
        ):
            state["used_products"][category] = []

    if not isinstance(state.get("published_ids"), list):
        state["published_ids"] = []

    return state


def choose_mode(state):
    counts = state["published"]
    affiliate_count = counts["affiliate"]
    community_count = counts["community"]

    if affiliate_count >= TARGET_AFFILIATE:
        return (
            "community"
            if community_count < TARGET_COMMUNITY
            else None
        )

    if community_count >= TARGET_COMMUNITY:
        return "affiliate"

    affiliate_progress = (
        affiliate_count / TARGET_AFFILIATE
        if TARGET_AFFILIATE else 1
    )

    community_progress = (
        community_count / TARGET_COMMUNITY
        if TARGET_COMMUNITY else 1
    )

    return (
        "affiliate"
        if affiliate_progress <= community_progress
        else "community"
    )


def normalize(value):
    return " ".join(
        re.findall(r"\w+", str(value).casefold())
    )


def get_hook(text):
    for line in str(text or "").splitlines():
        line = line.strip()
        if line:
            return line[:180]
    return ""


def load_products():
    if not DATABASE.exists():
        raise RuntimeError("products.csv tidak dijumpai.")

    required = [
        "Review Status",
        "Offer Link",
        "Sales Minimum",
        "Sales Value Proxy MYR",
        "Commission Rate",
        "Price",
        "Item Id",
        "Item Name",
    ]

    products = []

    with DATABASE.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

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
            if (
                str(row.get("Review Status", ""))
                .strip()
                .upper() != "CANDIDATE"
            ):
                continue

            link = str(row.get("Offer Link", "")).strip()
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
                    str(row["Commission Rate"])
                    .strip()
                    .rstrip("%")
                )
                price = float(row["Price"])
            except (ValueError, TypeError):
                continue

            if not all(
                math.isfinite(number)
                for number in (value, rate, price)
            ):
                continue

            if sales <= 0 or value <= 0 or price <= 0:
                continue

            if not 0 < rate <= 100:
                continue

            name = str(row.get("Item Name", "")).strip()
            item_id = str(row.get("Item Id", "")).strip()

            if not name or not item_id:
                continue

            products.append({
                "id": item_id,
                "name": name,
                "link": link,
                "sales": sales,
                "value": value,
                "rate": rate,
                "price": price,
            })

    return products


def choose_product(products, used_links, recent_links):
    eligible = [
        item for item in products
        if item["link"] not in used_links
        and item["link"] not in recent_links
    ]

    if not eligible:
        eligible = [
            item for item in products
            if item["link"] not in used_links
        ]

    if not eligible:
        return None

    max_value = max(item["value"] for item in eligible)
    max_sales = max(item["sales"] for item in eligible)
    max_rate = max(item["rate"] for item in eligible)

    for item in eligible:
        item["score"] = (
            0.60 * math.log1p(item["value"])
            / math.log1p(max_value)
            + 0.25 * math.log1p(item["sales"])
            / math.log1p(max_sales)
            + 0.15 * item["rate"] / max_rate
        )

    top = sorted(
        eligible,
        key=lambda item: item["score"],
        reverse=True,
    )[:10]

    return random.choices(
        top,
        weights=[
            max(item["score"], 0.01) ** 3
            for item in top
        ],
        k=1,
    )[0]


def get_recent_posts(api):
    try:
        return api.get_own_posts(limit=50)
    except ThreadsAPIError as exc:
        raise RuntimeError(
            "Tidak dapat membaca post sendiri. "
            "Penerbitan dibatalkan: " + str(exc)
        ) from None


def get_recent_links(rows):
    links = set()

    for row in rows:
        text = str(row.get("text") or "")
        attachment = str(
            row.get("link_attachment_url") or ""
        )

        for source in (text, attachment):
            matches = re.findall(
                r"https://s\.shopee\.com\.my/[^\s]+",
                source,
            )

            for match in matches:
                links.add(match.rstrip(".,)"))

    return links


def recent_texts(rows):
    return [
        str(row.get("text") or "")
        for row in rows
        if row.get("text")
    ]


def validate_caption(caption, recent, limit):
    caption = str(caption or "").strip()

    if not 20 <= len(caption) <= limit:
        return (
            f"Panjang caption {len(caption)} aksara; "
            f"had 20 hingga {limit}."
        )

    if re.search(
        r"https?://|www\.|[\[\]{}]|```|#|\*\*",
        caption,
        re.I,
    ):
        return "Caption mengandungi link, hashtag atau format terlarang."

    if re.search(
        r"\b(?:confirm|terbukti|jamin|guaranteed|"
        r"testimoni|stok hampir habis|termurah|viral)\b",
        caption,
        re.I,
    ):
        return "Caption mengandungi dakwaan tidak disahkan."

    if re.search(
        r"\b(?:aku|saya|kami|I)\b",
        caption,
        re.I,
    ):
        return "Caption menggunakan pengalaman diri yang tidak disahkan."

    if caption.count("\n\n") > 5:
        return "Caption terlalu panjang."

    current_hook = normalize(get_hook(caption))

    for old in recent:
        old_hook = normalize(get_hook(old))

        if not old_hook or not current_hook:
            continue

        similarity = SequenceMatcher(
            None,
            current_hook,
            old_hook,
        ).ratio()

        if similarity >= 0.82:
            return "Hook terlalu serupa dengan post terdahulu."

    return None


def make_topic(mode, product):
    if mode == "affiliate":
        return product["name"]

    recent_topics = memory.recent_topics(
        limit=50,
        category="community",
    )

    used = {
        normalize(item)
        for item in recent_topics
    }

    available = [
        topic for topic in COMMUNITY_TOPICS
        if normalize(topic) not in used
    ]

    if not available:
        available = COMMUNITY_TOPICS[:]

    return random.choice(available)


def build_context(mode, recent):
    successful_hooks = memory.successful_hooks(limit=10)

    previous_hooks = [
        get_hook(item)
        for item in recent[:20]
        if get_hook(item)
    ]

    context = {
        "mode": mode,
        "writing_strategy": random.choice(STRATEGIES),
        "previous_hooks_to_avoid": previous_hooks,
        "successful_hooks_from_own_memory": successful_hooks[:10],
        "time_in_malaysia": now_local().strftime(
            "%A, %d %B %Y, %I:%M %p"
        ),
        "style": (
            "Bahasa Melayu Malaysia santai, mesra, natural. "
            "Gaya sempoi seperti berkongsi dengan kawan."
        ),
        "rules": [
            "Tulis kandungan asli.",
            "Jangan salin post orang lain.",
            "Jangan reka pengalaman sendiri.",
            "Jangan reka harga, stok, rating atau testimoni.",
            "Jangan cipta dakwaan kesihatan atau keberkesanan.",
            "Elakkan hook yang sama dengan post terdahulu.",
            "Jangan gunakan hashtag secara automatik.",
            "Jangan masukkan URL.",
            "Jangan gunakan gaya bahasa buku.",
            "Jangan buat dakwaan yang tiada dalam maklumat produk.",
        ],
    }

    return json.dumps(context, ensure_ascii=False)


def generate_caption(brain, mode, product, recent):
    topic = make_topic(mode, product)
    context = build_context(mode, recent)

    product_data = None

    if mode == "affiliate":
        product_data = {
            "name": product["name"],
            "price_from_database": product["price"],
        }

        suffix = (
            f"\n\n{AFFILIATE_CTA} {product['link']}"
            f"\n\n{AFFILIATE_DISCLOSURE}"
        )
    else:
        suffix = ""

    limit = 500 - len(suffix)

    if limit < 80:
        raise RuntimeError(
            "Pautan/disclosure terlalu panjang untuk ruang caption."
        )

    last_error = None
    draft = ""

    for attempt in range(5):
        try:
            if attempt < 2 or not draft:
                draft = brain.draft_post(
                    topic=topic,
                    context=(
                        context
                        + f"\n\nWAJIB: Caption maksimum {limit} aksara. "
                        + "Sasarkan 220 hingga 300 aksara. "
                        + "Jangan masukkan CTA, URL atau disclosure."
                    ),
                    affiliate_product=product_data,
                ).strip()

            else:
                rewrite_prompt = f"""
Tulis semula caption Threads di bawah supaya lebih ringkas.

SYARAT:
- Bahasa Melayu Malaysia santai dan natural.
- Maksimum {limit} aksara termasuk ruang.
- Sasarkan 220 hingga 300 aksara.
- Kekalkan maksud utama.
- Jangan tambah fakta atau dakwaan baharu.
- Jangan masukkan URL, hashtag, CTA atau disclosure.
- Ayat mesti lengkap.
- Pulangkan caption sahaja.

TOPIK:
{topic}

CAPTION ASAL:
{draft}
"""

                draft = brain.clean_text(
                    brain.generate(
                        rewrite_prompt,
                        temperature=0.35,
                        max_tokens=350,
                    )
                )

            caption = brain.clean_text(draft)

            if mode == "affiliate":
                caption = re.sub(
                    r"https?://\S+",
                    "",
                    caption,
                ).strip()

                caption = re.sub(
                    r"Dapatkan\s+Disini\s*:?",
                    "",
                    caption,
                    flags=re.I,
                ).strip()

            reason = validate_caption(
                caption,
                recent,
                limit,
            )

            if reason is None:
                final_text = caption + suffix

                if len(final_text) <= 500:
                    return final_text, topic

                reason = "Jumlah aksara melebihi had Threads."

            last_error = reason

            print(
                f"[Semakan kandungan] Cubaan {attempt + 1}: "
                f"{reason}"
            )

        except GeminiError as exc:
            last_error = str(exc)
            print(
                f"[Gemini] Cubaan {attempt + 1} gagal: {exc}"
            )

    raise RuntimeError(
        "Gagal menghasilkan caption yang lulus semakan: "
        + str(last_error)
    )
