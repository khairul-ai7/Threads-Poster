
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


VERSION = "V11-GEMINI"
MY_TZ = timezone(timedelta(hours=8))

DATABASE = settings.database
STATE_FILE = settings.post_state_file

TARGET_AFFILIATE = settings.target_affiliate
TARGET_COMMUNITY = settings.target_community

AFFILIATE_CTA = "Dapatkan Disini:"
AFFILIATE_DISCLOSURE = ""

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
    memory_data = memory.load()
    performance = memory_data.get("performance", [])
    top_posts = []
    for item in performance:
        if not isinstance(item, dict):
            continue
        metrics = item.get("metrics", {})
        if not isinstance(metrics, dict):
            continue
        interactions = item.get("weighted_engagements", 0)
        views = metrics.get("views", 0)
        if interactions <= 0:
            continue
        top_posts.append({
            "category": item.get("category", "unknown"),
            "hook_pattern_reference": item.get("hook", "")[:160],
            "views": views,
            "likes": metrics.get("likes", 0),
            "replies": metrics.get("replies", 0),
            "reposts": metrics.get("reposts", 0),
            "weighted_engagements": interactions,
            "engagement_rate": item.get("engagement_rate"),
        })
    top_posts.sort(
        key=lambda item: (
            item.get("engagement_rate") is not None,
            item.get("engagement_rate") or 0,
            item.get("weighted_engagements") or 0,
        ),
        reverse=True,
    )
    top_posts = top_posts[:5]
    learned = {}
    try:
        learned = json.loads(Path("learning_state.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        learned = {}
    sessions = learned.get("sessions", []) if isinstance(learned, dict) else []
    latest_learning = sessions[-1] if sessions and isinstance(sessions[-1], dict) else {}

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
        "own_learning_patterns": latest_learning.get("hook_patterns", [])[:8],
        "own_learning_lessons": latest_learning.get("lessons", [])[:8],
        "own_learning_formats": latest_learning.get("formats", [])[:8],
        "own_learning_themes": latest_learning.get("themes", [])[:8],
        "own_learning_posting_windows": latest_learning.get("posting_windows", [])[:5],
        "best_performing_own_posts": top_posts,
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
            "Utamakan topik dan format yang menunjukkan interaksi baik dalam data post sendiri.",
            "Gunakan corak pembelajaran awam sebagai inspirasi sahaja; hasilkan ayat dan idea sendiri.",
            "Jangan salin hook atau caption post lama; cipta variasi baru.",
            "Gunakan waktu prestasi hanya sebagai petunjuk analitik; jangan dakwa waktu terbaik jika sampel tidak mencukupi.",
            "Jangan buat dakwaan yang tiada dalam maklumat produk.",
        ],
    }

    return json.dumps(context, ensure_ascii=False)


def fallback_caption(mode, product, topic, recent, limit):
    """Build a short, factual caption without depending on the AI service."""
    if mode == "affiliate":
        name = re.sub(r"[^\w\s&+.,()/-]", " ", product.get("name", ""))
        name = " ".join(name.split()).strip(" -,.")
        if len(name) > 105:
            name = name[:102].rsplit(" ", 1)[0].rstrip(" -,.") + "..."
        candidates = [
            f"Tengah cari {name}? Semak variasi dan spesifikasi dulu sebelum checkout.",
            f"{name} nampak menarik? Bandingkan pilihan dan pilih ikut keperluan.",
            f"Nak pilih {name}? Pastikan saiz dan fungsinya sesuai dengan kegunaan.",
        ]
    else:
        candidates = [
            f"{topic}: semak keperluan dan bajet sebelum checkout.",
            "Sebelum checkout, bandingkan harga dan kos penghantaran dulu.",
            "Beli ikut keperluan, bukan sebab nampak menarik semata-mata.",
        ]

    for candidate in candidates:
        candidate = candidate.strip()
        if len(candidate) > limit:
            candidate = candidate[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "."
        reason = validate_caption(candidate, recent, limit)
        if reason is None:
            return candidate

    # Final unique, short neutral fallback if recent hooks overlap.
    final = "Semak keperluan dan bajet dulu sebelum checkout."
    if len(final) <= limit and validate_caption(final, recent, limit) is None:
        return final
    raise RuntimeError("Caption sandaran tidak melepasi semakan kandungan.")


def generate_caption(brain, mode, product, recent):
    topic = make_topic(mode, product)
    context = build_context(mode, recent)

    product_data = None
    if mode == "affiliate":
        product_data = {
            "name": product["name"],
            "price_from_database": product["price"],
        }
        suffix = f"\n\n{AFFILIATE_CTA} {product['link']}"
    else:
        suffix = ""

    # Keep the actual post short and leave room for the affiliate link
    # plus the topic hashtags appended later.
    limit = min(180, 420 - len(suffix))
    if limit < 60:
        raise RuntimeError("Pautan/disclosure terlalu panjang untuk ruang caption.")

    # Try Gemini once. API errors or invalid drafts fall back locally.
    try:
        draft = brain.draft_post(
            topic=topic,
            context=(
                context
                + f"\n\nWAJIB: Maksimum {limit} aksara. "
                + "Sasarkan 80 hingga 150 aksara sahaja. "
                + "Utamakan satu ayat ringkas; maksimum dua ayat pendek. "
                + "Jangan masukkan CTA, URL atau disclosure."
            ),
            affiliate_product=product_data,
        ).strip()
        caption = brain.clean_text(draft)

        if mode == "affiliate":
            caption = re.sub(r"https?://\S+", "", caption).strip()
            caption = re.sub(
                r"Dapatkan\s+Disini\s*:?", "", caption, flags=re.I
            ).strip()

        reason = validate_caption(caption, recent, limit)
        if reason is None and len(caption + suffix) <= 500:
            print("[Caption] Gemini berjaya; semakan lulus.")
            return caption + suffix, topic

        print("[Caption] Draf Gemini ditolak:", reason or "melebihi had Threads.")
    except GeminiError as exc:
        print("[Caption] Gemini tidak tersedia; guna caption sandaran:", str(exc)[:240])

    caption = fallback_caption(mode, product, topic, recent, limit)
    final_text = caption + suffix
    if len(final_text) > 500:
        raise RuntimeError("Caption sandaran melebihi had 500 aksara.")
    print("[Caption] Sandaran tempatan berjaya; panjang:", len(final_text), "/ 500")
    return final_text, topic

def select_topic_and_hashtags(mode, product, topic):
    """Choose one Threads topic tag and three relevant visible hashtags."""
    source = " ".join([
        str(topic or ""),
        str(product.get("name", "") if isinstance(product, dict) else ""),
    ]).casefold()

    topic_rules = [
        (("telefon", "gajet", "laptop", "tablet", "charger", "earphone", "headphone", "powerbank", "tech", "elektronik"), "Teknologi", ["#Gajet", "#Teknologi", "#Malaysia"]),
        (("baju", "kasut", "seluar", "dress", "tudung", "fashion", "fesyen", "shirt", "sandal", "beg"), "Fesyen", ["#Fesyen", "#GayaHidup", "#Malaysia"]),
        (("skincare", "makeup", "kosmetik", "serum", "lip", "beauty", "kecantikan", "tudung"), "Kecantikan dan Penjagaan Diri", ["#Kecantikan", "#PenjagaanDiri", "#Malaysia"]),
        (("dapur", "rumah", "storage", "organizer", "clean", "pembersih", "perabot", "lampu", "dekorasi"), "Rumah dan Gaya Hidup", ["#BarangRumah", "#GayaHidup", "#Malaysia"]),
        (("makanan", "food", "snack", "kopi", "minuman", "masak", "kitchen"), "Makanan", ["#Makanan", "#FoodMalaysia", "#Malaysia"]),
        (("kerja", "pejabat", "office", "kurier", "parcel", "shipping", "courier"), "Kehidupan Harian", ["#TipsHarian", "#KehidupanHarian", "#Malaysia"]),
        (("travel", "beg luggage", "suitcase", "hotel", "camping", "outdoor"), "Travel", ["#TravelMalaysia", "#Travel", "#Malaysia"]),
        (("fitness", "gym", "sport", "sukan", "running", "kasut lari"), "Sukan dan Kecergasan", ["#Kecergasan", "#Sukan", "#Malaysia"]),
        (("kereta", "motor", "car", "automotif", "dashcam", "tayar"), "Automotif", ["#Automotif", "#AksesoriKereta", "#Malaysia"]),
    ]

    for keywords, topic_tag, hashtags in topic_rules:
        if any(word in source for word in keywords):
            return topic_tag, hashtags

    if mode == "community":
        if any(word in source for word in ("bajet", "belanja", "harga", "kos")):
            return "Pengurusan Kewangan", ["#Bajet", "#TipsBerbelanja", "#Malaysia"]
        if any(word in source for word in ("beli", "checkout", "produk", "shopping")):
            return "Shopping", ["#TipsMembeli", "#ShoppingMalaysia", "#Malaysia"]
        return "Gaya Hidup", ["#GayaHidup", "#TipsHarian", "#Malaysia"]

    return "Shopping", ["#ShoppingMalaysia", "#PilihanBijak", "#Malaysia"]


def record_published(state, mode, product, post_id, caption, topic):
    state["published"][mode] += 1

    if product:
        used = state["used_products"]["affiliate"]

        if product["link"] not in used:
            used.append(product["link"])

        state["used_products"]["affiliate"] = used[-200:]

    if post_id not in state["published_ids"]:
        state["published_ids"].append(post_id)

    state["published_ids"] = state["published_ids"][-500:]

    save_json(STATE_FILE, state)

    memory.record(
        "posts",
        str(post_id),
        {
            "mode": mode,
            "topic": topic,
            "text": caption,
            "status": "published",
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
                "status": "published",
                "post_id": str(post_id),
            },
        )

    memory.log(
        "post_publish",
        "success",
        f"mode={mode}; post_id={post_id}; topic={topic}",
    )


def main():
    print("=" * 50)
    print(f"THREADS AI AUTOPILOT {VERSION}")
    print("Akaun:", settings.account_username)
    print("Tarikh Malaysia:", today_string())
    print("Auto-post dibenarkan:", live_posting_allowed())
    print("=" * 50)

    live_mode = live_posting_allowed()
    print("Mod:", "LIVE" if live_mode else "DRY-RUN (tiada post dihantar)")

    if not settings.threads_token or not settings.threads_user_id:
        raise RuntimeError(
            "THREADS_TOKEN atau THREADS_USER_ID belum ditetapkan."
        )

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY belum ditetapkan.")

    state = load_state()

    print(
        "Rekod post hari ini:",
        json.dumps(state["published"], ensure_ascii=False),
    )

    mode = choose_mode(state)

    if mode is None:
        print(
            "SASARAN SELESAI: "
            f"{TARGET_AFFILIATE} affiliate + "
            f"{TARGET_COMMUNITY} komuniti."
        )
        return

    api = ThreadsAPI()
    brain = AIBrain()

    rows = get_recent_posts(api)
    recent = recent_texts(rows)
    recent_links = get_recent_links(rows)

    print("Post sendiri dibaca:", len(rows))

    product = None

    if mode == "affiliate":
        products = load_products()

        print("Produk layak:", len(products))

        if not products:
            raise RuntimeError("Tiada produk affiliate yang layak.")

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

        print("Produk dipilih:", product["name"])
        print("ID produk:", product["id"])

    print("Jenis post:", mode.upper())

    caption, topic = generate_caption(
        brain,
        mode,
        product,
        recent,
    )

    topic_tag, hashtags = select_topic_and_hashtags(
        mode,
        product,
        topic,
    )
    caption = caption.rstrip() + chr(10) + chr(10) + " ".join(hashtags)

    if len(caption) > 500:
        raise RuntimeError("Caption bersama hashtag melebihi had 500 aksara.")

    print("\n========== KANDUNGAN ==========")
    print(caption)
    print("================================")
    print("Tag topik:", topic_tag)
    print("Hashtag:", " ".join(hashtags))
    print("Panjang:", len(caption), "/ 500")

    if live_mode:
        print("\nMenghantar post ke Threads...")
        post_id = api.create_text_post(caption, topic_tag=topic_tag)
        if not post_id:
            raise RuntimeError("Threads tidak mengesahkan penerbitan.")
        record_published(state, mode, product, str(post_id), caption, topic)
        print("\nPOST BERJAYA DITERBITKAN!")
        print("Post ID:", post_id)
    else:
        state["preview"][mode] = safe_int(state["preview"].get(mode)) + 1
        save_json(STATE_FILE, state)
        print("\nDRY-RUN BERJAYA: caption disediakan, tiada post dihantar.")
    print(
        "Affiliate hari ini:",
        state["published"]["affiliate"],
        "/",
        TARGET_AFFILIATE,
    )
    print(
        "Komuniti hari ini:",
        state["published"]["community"],
        "/",
        TARGET_COMMUNITY,
    )
    print("=" * 50)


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
