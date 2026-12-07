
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


VERSION = "V2-AI-STRATEGIST"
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
    affiliate_learned = {}
    try:
        affiliate_learned = json.loads(
            Path("affiliate_learning_state.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        affiliate_learned = {}
    affiliate_sessions = (
        affiliate_learned.get("sessions", [])
        if isinstance(affiliate_learned, dict) else []
    )
    latest_affiliate_learning = (
        affiliate_sessions[-1]
        if affiliate_sessions and isinstance(affiliate_sessions[-1], dict)
        else {}
    )

    previous_hooks = [
        get_hook(item)
        for item in recent[:20]
        if get_hook(item)
    ]

    context = {
        "mode": mode,
        "previous_hooks_to_avoid": previous_hooks,
        "successful_hooks_from_own_memory": successful_hooks[:10],
        "public_creator_learning": {
            "themes": latest_learning.get("themes", [])[:8],
            "hook_patterns": latest_learning.get("hook_patterns", [])[:8],
            "formats": latest_learning.get("formats", [])[:8],
            "lessons": latest_learning.get("lessons", [])[:8],
            "avoid": latest_learning.get("avoid", [])[:8],
        },
        "affiliate_creator_learning": {
            "topics": latest_affiliate_learning.get("topics", [])[:8],
            "hook_formulas": latest_affiliate_learning.get("hook_formulas", [])[:8],
            "content_methods": latest_affiliate_learning.get("content_methods", [])[:8],
            "affiliate_lessons": latest_affiliate_learning.get("affiliate_lessons", [])[:8],
            "pitfalls": latest_affiliate_learning.get("pitfalls", [])[:8],
        },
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


def generate_content_plan(brain, mode, product, recent):
    """Ask AI to decide the product interpretation and complete content strategy."""
    context = build_context(mode, recent)
    product_data = None
    if mode == "affiliate":
        product_data = {
            "name": product["name"],
            "price_myr": product["price"],
            "item_id": product["id"],
        }
        suffix = f"\\n\\n{AFFILIATE_CTA} {product['link']}"
    else:
        suffix = ""

    hashtag_reserve = 90
    max_chars = min(160, 500 - len(suffix) - hashtag_reserve)
    if max_chars < 45:
        raise RuntimeError("Ruang caption tidak mencukupi untuk pautan affiliate.")

    try:
        plan = brain.plan_content(
            mode=mode,
            product_data=product_data,
            learning_context=context,
            recent_posts="\\n".join(recent[:20]),
            max_chars=max_chars,
        )
    except GeminiError as exc:
        # Fail closed: do not silently fall back to hard-coded topics/hashtags.
        raise RuntimeError(
            "AI gagal merancang kandungan. Posting dibatalkan supaya "
            "sistem tidak kembali kepada strategi statik: " + str(exc)[:240]
        ) from None

    topic = str(plan.get("topic") or "").strip()[:180]
    topic_tag = str(plan.get("threads_topic") or "").strip()[:40]
    caption = brain.clean_text(str(plan.get("caption") or ""))
    raw_hashtags = plan.get("hashtags", [])
    if not isinstance(raw_hashtags, list):
        raw_hashtags = []
    hashtags = []
    for item in raw_hashtags:
        tag = str(item or "").strip()
        if not re.fullmatch(r"#[\\w]{1,40}", tag, flags=re.UNICODE):
            continue
        if tag.casefold() not in {value.casefold() for value in hashtags}:
            hashtags.append(tag)
        if len(hashtags) >= 4:
            break

    if not topic or not topic_tag or not caption or len(hashtags) < 2:
        raise RuntimeError("Pelan AI tidak lengkap: topik, label, caption dan sekurang-kurangnya 2 hashtag diperlukan.")
    if len(caption) > max_chars:
        raise RuntimeError("Caption AI melebihi had aksara.")
    reason = validate_caption(caption, recent, max_chars)
    if reason:
        raise RuntimeError("Caption AI gagal semakan keselamatan: " + reason)

    final_text = caption + suffix + "\\n\\n" + " ".join(hashtags)
    if len(final_text) > 500:
        raise RuntimeError("Caption, pautan dan hashtag melebihi had Threads.")

    print("[AI Strategy] Jenis produk:", str(plan.get("product_type") or "—")[:100])
    print("[AI Strategy] Tujuan:", str(plan.get("product_purpose") or "—")[:180])
    print("[AI Strategy] Sudut:", str(plan.get("content_angle") or "—")[:180])
    print("[AI Strategy] Keyakinan:", str(plan.get("confidence") or "unknown"))
    print("[AI Strategy] Sebab:", str(plan.get("reasoning") or "—")[:240])
    print("[AI Strategy] Topik:", topic)
    print("[AI Strategy] Hashtag:", " ".join(hashtags))
    print("[Caption] Pelan AI lulus semua semakan.")
    return final_text, topic, topic_tag, plan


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

    caption, topic, topic_tag, content_plan = generate_content_plan(
        brain,
        mode,
        product,
        recent,
    )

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
