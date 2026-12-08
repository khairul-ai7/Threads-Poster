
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
TARGET_ORGANIC = settings.target_organic

AFFILIATE_CTA = "Dapatkan Disini:"
AFFILIATE_DISCLOSURE = ""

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
                "organic": 0,
            },
            "preview": {
                "affiliate": 0,
                "community": 0,
                "organic": 0,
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
        state[group]["organic"] = safe_int(
            state[group].get("organic")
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


def has_public_creator_learning(path="learning_state.json"):
    """Return True only when usable learning from external public Threads exists."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    sessions = data.get("sessions", []) if isinstance(data, dict) else []
    if not isinstance(sessions, list):
        return False

    for session in reversed(sessions):
        if not isinstance(session, dict):
            continue
        if session.get("source") != "public_threads":
            continue
        if safe_int(session.get("posts_analyzed")) <= 0:
            continue
        if any(
            isinstance(session.get(key), list) and session.get(key)
            for key in ("themes", "hook_patterns", "formats", "lessons")
        ):
            return True
    return False

def has_usable_organic_learning(path="learning_state.json"):
    """Allow original posts to learn from public creators OR measured own-account insights."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    sessions = data.get("sessions", []) if isinstance(data, dict) else []
    if not isinstance(sessions, list):
        return False

    for session in reversed(sessions):
        if not isinstance(session, dict):
            continue
        source = session.get("source")
        if source == "public_threads":
            sample_count = safe_int(session.get("posts_analyzed"))
        elif source == "own_threads_insights":
            sample_count = max(
                safe_int(session.get("measured_posts")),
                safe_int(session.get("qualified_posts")),
            )
        else:
            continue
        if sample_count <= 0:
            continue
        if any(
            isinstance(session.get(key), list) and session.get(key)
            for key in ("themes", "hook_patterns", "formats", "lessons")
        ):
            return True
    return False


def choose_mode(state, unavailable_categories=None):
    """Choose the most under-filled available category using target progress."""
    targets = {
        "affiliate": TARGET_AFFILIATE,
        "community": TARGET_COMMUNITY,
        "organic": TARGET_ORGANIC,
    }
    unavailable = {
        str(value).strip().lower()
        for value in (unavailable_categories or ())
    }
    counts = state["published"]
    pending = [
        (category, counts.get(category, 0) / target)
        for category, target in targets.items()
        if category not in unavailable
        and target > 0
        and counts.get(category, 0) < target
    ]
    if not pending:
        return None
    selected = min(
        pending,
        key=lambda item: (item[1], list(targets).index(item[0])),
    )
    return selected[0]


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


def sanitize_topic_tag(value):
    """Normalize a Gemini topic label to the Threads API constraints."""
    tag = str(value or "").strip()
    tag = re.sub(r"[.&]", " ", tag)
    tag = re.sub(r"\s+", " ", tag).strip()
    return tag[:50].strip()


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
    def usable_learning_session(item):
        if not isinstance(item, dict):
            return False
        source = item.get("source")
        if source == "public_threads":
            sample_count = safe_int(item.get("posts_analyzed"))
        elif source == "own_threads_insights":
            sample_count = max(
                safe_int(item.get("measured_posts")),
                safe_int(item.get("qualified_posts")),
            )
        else:
            return False
        return sample_count > 0 and any(
            isinstance(item.get(key), list) and item.get(key)
            for key in ("themes", "hook_patterns", "formats", "lessons")
        )

    public_sessions = [
        item for item in sessions
        if isinstance(item, dict)
        and item.get("source") == "public_threads"
        and usable_learning_session(item)
    ]
    own_sessions = [
        item for item in sessions
        if isinstance(item, dict)
        and item.get("source") == "own_threads_insights"
        and usable_learning_session(item)
    ]
    # Prefer public creator patterns when Meta access is available. Otherwise
    # use measured first-party insights; never pretend they came from creators.
    latest_learning = (
        public_sessions[-1] if public_sessions
        else own_sessions[-1] if own_sessions
        else {}
    )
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
            "knowledge_notes": latest_learning.get("knowledge_notes", [])[:8],
        },
        "public_creator_learning_source": {
            "source": latest_learning.get("source", ""),
            "date": latest_learning.get("date", ""),
            "posts_analyzed": latest_learning.get("posts_analyzed", 0),
            "measured_posts": latest_learning.get("measured_posts", 0),
            "qualified_posts": latest_learning.get("qualified_posts", 0),
            "slot": latest_learning.get("slot", ""),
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


def generate_content_plan(brain, mode, product, recent):
    """Ask AI to decide the product interpretation and complete content strategy."""
    context = build_context(mode, recent)
    product_data = None
    if mode == "organic":
        learning = json.loads(context)
        source = learning.get("public_creator_learning_source", {})
        patterns = learning.get("public_creator_learning", {})
        source_type = source.get("source")
        sample_count = (
            safe_int(source.get("posts_analyzed"))
            if source_type == "public_threads"
            else max(
                safe_int(source.get("measured_posts")),
                safe_int(source.get("qualified_posts")),
            )
            if source_type == "own_threads_insights"
            else 0
        )
        if (
            sample_count <= 0
            or not any(patterns.get(key) for key in ("themes", "hook_patterns", "formats", "lessons"))
        ):
            raise RuntimeError(
                "Post biasa dibatalkan: tiada data pembelajaran yang sah daripada "
                "creator awam atau insight terukur akaun sendiri."
            )
        print(
            f"[Organic Learning] Sumber: {source_type} | "
            f"tarikh={source.get('date') or source.get('generated_at', '')} | "
            f"sampel={sample_count}"
        )
    if mode == "affiliate":
        product_data = {
            "name": product["name"],
            "price_myr": product["price"],
            "item_id": product["id"],
        }
        suffix = f"\n\n{AFFILIATE_CTA} {product['link']}"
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
            recent_posts="\n".join(recent[:20]),
            max_chars=max_chars,
        )
    except GeminiError as exc:
        # Fail closed: do not silently fall back to hard-coded topics/hashtags.
        raise RuntimeError(
            "AI gagal merancang kandungan. Posting dibatalkan supaya "
            "sistem tidak kembali kepada strategi statik: " + str(exc)[:240]
        ) from None

    topic = str(plan.get("topic") or "").strip()[:180]
    topic_tag = sanitize_topic_tag(plan.get("threads_topic")) or sanitize_topic_tag(topic)
    caption = brain.clean_text(str(plan.get("caption") or ""))
    raw_hashtags = plan.get("hashtags", [])
    if not isinstance(raw_hashtags, list):
        raw_hashtags = []
    hashtags = []
    for item in raw_hashtags:
        tag = str(item or "").strip()
        if not re.fullmatch(r"#[\w]{1,40}", tag, flags=re.UNICODE):
            continue
        if tag.casefold() not in {value.casefold() for value in hashtags}:
            hashtags.append(tag)
        if len(hashtags) >= 4:
            break

    if not topic or not caption or len(hashtags) < 2:
        raise RuntimeError("Pelan AI tidak lengkap: topik, caption dan sekurang-kurangnya 2 hashtag diperlukan.")
    if not topic_tag:
        print("[AI Strategy] Label topik tidak tersedia selepas sanitasi; post akan diterbitkan tanpa topic tag.")
    if len(caption) > max_chars:
        raise RuntimeError("Caption AI melebihi had aksara.")
    reason = validate_caption(caption, recent, max_chars)
    if reason:
        raise RuntimeError("Caption AI gagal semakan keselamatan: " + reason)

    final_text = caption + suffix + "\n\n" + " ".join(hashtags)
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
    return final_text, topic, topic_tag, plan, hashtags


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

    unavailable_categories = set()
    organic_remaining = (
        TARGET_ORGANIC > safe_int(state["published"].get("organic"))
    )
    if organic_remaining and not has_usable_organic_learning():
        unavailable_categories.add("organic")
        print(
            "[DEFER] Sasaran post biasa ditangguhkan: tiada sampel pembelajaran "
            "creator awam atau insight akaun sendiri yang sah. Sasaran lain diteruskan."
        )

    mode = choose_mode(
        state,
        unavailable_categories=unavailable_categories,
    )

    if mode is None:
        if unavailable_categories:
            print(
                "TIADA KATEGORI LAIN UNTUK DITERBITKAN. "
                "Post biasa kekal ditangguhkan sehingga data pembelajaran yang sah tersedia "
                f"({safe_int(state['published'].get('organic'))}/{TARGET_ORGANIC})."
            )
        else:
            print(
                "SASARAN SELESAI: "
                f"{TARGET_AFFILIATE} affiliate + "
                f"{TARGET_COMMUNITY} komuniti + "
                f"{TARGET_ORGANIC} post biasa."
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

    caption, topic, topic_tag, content_plan, hashtags = generate_content_plan(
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
    print(
        "Post biasa hari ini:",
        state["published"]["organic"],
        "/",
        TARGET_ORGANIC,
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
