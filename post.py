
"""Threads AI Autopilot V7 - memory-connected preview engine.

Safety:
- Preview only. This version never publishes to Threads.
- Keeps published and preview counters separate.
- Uses AI memory for topic and hook variation.
- Uses only product data supplied in products.csv.
"""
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

from config import settings
from ai_brain import AIBrain, GeminiError
from threads_api import ThreadsAPI, ThreadsAPIError
from memory import memory


VERSION = "V7"
MY_TZ = timezone(timedelta(hours=8))

DATABASE = settings.database
STATE_FILE = settings.post_state_file

TARGET_AFFILIATE = settings.target_affiliate
TARGET_COMMUNITY = settings.target_community

# HARD SAFETY LOCK:
# This version only generates previews.
# No API publishing method is called anywhere in this file.
PREVIEW_ONLY = True

AFFILIATE_DISCLOSURE = (
    "Pautan affiliate. Akaun ini mungkin menerima "
    "komisen tanpa kos tambahan kepada anda."
)

AFFILIATE_CTA = "Dapatkan Disini:"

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

    # Preserve existing counters if they belong to today.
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

    return state


def safe_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def choose_mode(state):
    counts = state["preview"]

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


def record_preview(state, mode, product=None):
    state["preview"][mode] += 1

    if product:
        used = state["used_products"]["affiliate"]

        if product["link"] not in used:
            used.append(product["link"])

        state["used_products"]["affiliate"] = used[-200:]


def normalize(text):
    return " ".join(re.findall(r"\w+", str(text).casefold()))


def get_hook(text):
    for line in str(text or "").splitlines():
        line = line.strip()
        if line:
            return line[:180]
    return ""


def load_products():
    if not DATABASE.exists():
        raise RuntimeError("products.csv tidak dijumpai.")

    products = []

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
            if str(row.get("Review Status", "")).strip().upper() != "CANDIDATE":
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
                    str(row["Commission Rate"]).strip().rstrip("%")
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
            "Preview dibatalkan supaya sejarah post tidak diandaikan kosong. "
            + str(exc)
        ) from None


def get_recent_links(rows):
    links = set()

    for row in rows:
        text = str(row.get("text") or "")
        attachment = str(row.get("link_attachment_url") or "")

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
        return "Caption mengandungi dakwaan yang tidak disahkan."

    if re.search(
        r"\b(?:aku|saya|kami|I)\b",
        caption,
        re.I,
    ):
        return "Caption menggunakan pengalaman diri yang tidak disahkan."

    if caption.count("\n\n") > 5:
        return "Caption terlalu panjang atau terlalu banyak perenggan."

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
            return "Hook terlalu serupa dengan kandungan terdahulu."

    return None


def make_topic(mode, product):
    if mode == "affiliate":
        return product["name"]

    recent_topics = memory.recent_topics(
        limit=50,
        category="community",
    )

    available = [
        topic for topic in COMMUNITY_TOPICS
        if normalize(topic) not in {
            normalize(item) for item in recent_topics
        }
    ]

    if not available:
        available = COMMUNITY_TOPICS[:]

    return random.choice(available)


def build_context(mode, recent, successful_hooks):
    strategy = random.choice(STRATEGIES)

    previous_hooks = [
        get_hook(item)
        for item in recent[:20]
        if get_hook(item)
    ]

    context = {
        "mode": mode,
        "writing_strategy": strategy,
        "previous_hooks_to_avoid": previous_hooks,
        "successful_hooks_from_own_memory": successful_hooks[:10],
        "time_in_malaysia": now_local().strftime(
            "%A, %d %B %Y, %I:%M %p"
        ),
        "style": (
            "Bahasa Melayu Malaysia yang santai, mesra, "
            "natural dan tidak berbunyi seperti iklan keras."
        ),
        "rules": [
            "Tulis kandungan asli, jangan salin post orang lain.",
            "Jangan reka pengalaman sendiri.",
            "Jangan reka harga, stok, rating atau testimoni.",
            "Jangan cipta dakwaan kesihatan atau keberkesanan.",
            "Elakkan hook yang sama dengan post terdahulu.",
            "Jangan gunakan hashtag secara automatik.",
            "Jangan masukkan URL.",
            "Jangan gunakan gaya bahasa buku.",
        ],
    }

    return json.dumps(context, ensure_ascii=False)


def generate_caption(brain, mode, product, recent):
    topic = make_topic(mode, product)

    successful_hooks = memory.successful_hooks(limit=10)

    context = build_context(
        mode,
        recent,
        successful_hooks,
    )

    product_data = None

    if mode == "affiliate":
        product_data = {
            "name": product["name"],
            "price_from_database": product["price"],
        }

    # Generate through the shared AI brain.
    last_error = None

    for attempt in range(3):
        try:
            caption = brain.draft_post(
                topic=topic,
                context=context,
                affiliate_product=product_data,
            ).strip()

            if mode == "affiliate":
                # Remove an accidental AI-generated URL or CTA.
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

                suffix = (
                    f"\n\n{AFFILIATE_CTA}: {product['link']}"
                    f"\n\n{AFFILIATE_DISCLOSURE}"
                )
            else:
                suffix = ""

            limit = 500 - len(suffix)

            reason = validate_caption(
                caption,
                recent,
                limit,
            )

            if reason is None:
                final_text = caption + suffix

                if len(final_text) <= 500:
                    memory.record_topic(
                        topic,
                        category=mode,
                    )
                    return final_text, topic

                reason = "Jumlah aksara melebihi had Threads."

            last_error = reason
            print(
                f"[Quality Check] Cubaan {attempt + 1}: "
                f"{reason}"
            )

            # Add correction guidance to the next generation.
            context += (
                "\n\nPEMBETULAN WAJIB: "
                + str(reason)
                + " Tulis versi baharu yang berbeza."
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


def main():
    print("=" * 48)
    print(f"THREADS AI AUTOPILOT {VERSION}")
    print("Akaun:", settings.account_username)
    print("Tarikh Malaysia:", today_string())
    print("MODE: PREVIEW ONLY")
    print("Live publishing: LOCKED")
    print("=" * 48)

    if not settings.threads_token or not settings.threads_user_id:
        raise RuntimeError(
            "THREADS_TOKEN atau THREADS_USER_ID belum ditetapkan."
        )

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY belum ditetapkan.")

    state = load_state()

    print(
        "Rekod preview hari ini:",
        json.dumps(state["preview"], ensure_ascii=False),
    )

    print(
        "Rekod posting sebenar:",
        json.dumps(state["published"], ensure_ascii=False),
    )

    mode = choose_mode(state)

    if mode is None:
        print(
            "SASARAN PREVIEW HARIAN SELESAI: "
            f"{TARGET_AFFILIATE} affiliate + "
            f"{TARGET_COMMUNITY} komuniti."
        )
        return

    # Threads API is used only to read the user's own posts.
    api = ThreadsAPI()
    brain = AIBrain()

    rows = get_recent_posts(api)
    recent = recent_texts(rows)
    recent_links = get_recent_links(rows)

    print("Post sendiri dibaca:", len(rows))

    products = []

    if mode == "affiliate":
        products = load_products()
        print("Produk layak:", len(products))

        if not products:
            raise RuntimeError("Tiada produk affiliate yang layak.")

    product = None

    if mode == "affiliate":
        used_links = set(
            state["used_products"]["affiliate"]
        )

        product = choose_product(
            products,
            used_links,
            recent_links,
        )

        if product is None:
            raise RuntimeError(
                "Tiada produk unik yang boleh dipilih."
            )

        print(
            "Produk dipilih:",
            product["id"],
            "| skor:",
            round(product["score"], 3),
        )

    print("Mod posting:", mode.upper())

    caption, topic = generate_caption(
        brain,
        mode,
        product,
        recent,
    )

    if len(caption) > 500:
        raise RuntimeError("Caption melebihi had 500 aksara.")

    print("\n========== PREVIEW CONTENT ==========")
    print(caption)
    print("=====================================")
    print("Panjang:", len(caption), "/ 500")

    # Record preview only. Never increment published counters.
    record_preview(
        state,
        mode,
        product,
    )

    save_json(STATE_FILE, state)

    # Store generated preview in persistent AI memory.
    preview_id = (
        today_string()
        + "-"
        + mode
        + "-"
        + str(state["preview"][mode])
    )

    memory.record(
        "posts",
        preview_id,
        {
            "mode": mode,
            "topic": topic,
            "text": caption,
            "status": "preview_only",
            "product_id": product["id"] if product else None,
            "created_at": now_local().isoformat(
                timespec="seconds"
            ),
        },
    )

    if product:
        memory.record(
            "promoted_products",
            product["id"],
            {
                "name": product["name"],
                "link": product["link"],
                "status": "preview_only",
            },
        )

    memory.log(
        "post_preview",
        "completed",
        (
            f"mode={mode}; "
            f"topic={topic}; "
            f"length={len(caption)}; "
            "live_published=false"
        ),
    )

    print("\nPREVIEW BERJAYA DISIMPAN.")
    print("Preview slot:", json.dumps(state["preview"]))
    print("Posting sebenar:", json.dumps(state["published"]))
    print("AI memory:", memory.summary())
    print("Tiada post diterbitkan ke Threads.")
    print("=" * 48)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        message = str(exc)

        for secret in (
            settings.threads_token,
            settings.gemini_api_key,
        ):
            if secret:
                message = message.replace(secret, "***")

        print("RALAT:", message)
        sys.exit(1)
