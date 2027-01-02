from __future__ import annotations

import csv
import json
import math
import os
import random
import re
import sys
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from affiliate_media import (
    affiliate_recommendation,
    approved_hook_copy,
    approved_hook_url,
    approved_hook_variants,
)
from ai_brain import AIBrain, GeminiError
from config import live_posting_allowed, settings
from memory import memory
from posting_policy import (
    MY_TZ,
    AffiliateWindowClosed,
    affiliate_posting_allowed,
    require_affiliate_window,
)
from state_io import save_json
from threads_api import ThreadsAPI, ThreadsAPIError
from topic_policy import retired_topic
from writing_style import affiliate_copy_issue, casual_style_issue

VERSION = "V1-AI"

DATABASE = settings.database
STATE_FILE = settings.post_state_file

TARGET_AFFILIATE = settings.target_affiliate
TARGET_COMMUNITY = settings.target_community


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


class CaptionValidationError(GeminiError):
    """All generated drafts failed the local caption checks."""


def now_local():
    return datetime.now(MY_TZ)


def today_string():
    return now_local().strftime("%Y-%m-%d")


def safe_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


LIFE_TOPICS = [
    "Perbualan affiliate: apa yang buat orang yakin sebelum beli barang melalui link affiliate?",
    "Perbualan affiliate: korang lebih percaya review jujur, video demo atau komen pembeli?",
    "Perbualan affiliate: apa tanda-tanda content review yang nampak terlalu menjual?",
    "Perbualan affiliate: pernah tak jumpa barang murah tetapi masih ragu-ragu nak checkout?",
    "Perbualan affiliate: apa maklumat produk yang korang wajib tahu sebelum membeli?",
    "Perbualan affiliate: korang suka tengok perbandingan beberapa produk atau satu review mendalam?",
    "Perbualan affiliate: apa pengalaman korang dengan barang viral yang akhirnya berbaloi atau mengecewakan?",
    "Perbualan membeli-belah: korang tengok saiz atau bahan dulu sebelum beli?",
    "Perbualan affiliate: apa kategori barang yang korang selalu cari review sebelum beli?",
    "Perbualan harian: cara orang urus gaji, komitmen dan perbelanjaan kecil",
    "Perbualan harian: rutin selepas balik kerja dan cara recharge tenaga",
    "Perbualan harian: pilihan makanan, tempat makan dan tip berjimat",
    "Perbualan harian: teknologi dan aplikasi yang betul-betul memudahkan hidup",
    "Perbualan harian: pengalaman membeli-belah online dan tip elak tersalah beli",
    "Perbualan santai: pendapat berbeza tentang perkara kecil dalam kehidupan",
    "Perbualan santai: pilihan A atau B yang mudah orang jawab dan beri sebab",
    "Perbualan santai: tip praktikal rumah, keluarga, kerja dan kehidupan",
    "Perbualan santai: perkara kecil yang orang harap lebih ramai faham",
]


def choose_life_topic(state):
    last_seen = {}
    for index, item in enumerate(state.get("used_topics", [])):
        value = str(item)
        if value.startswith(("Life / Cerita Kehidupan:", "Perbualan:")):
            value = value.split(":", 1)[1].strip()
        last_seen[normalize(value)] = index
    available = [topic for topic in LIFE_TOPICS if normalize(topic) not in last_seen]
    if available:
        return random.choice(available)
    return min(LIFE_TOPICS, key=lambda topic: last_seen[normalize(topic)])


def load_state():
    today = today_string()

    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}

    if not isinstance(state, dict):
        state = {}

    previous_last_published_at = str(state.get("last_published_at") or "")
    previous_pending_affiliate_threads = state.get("pending_affiliate_threads", [])
    if not isinstance(previous_pending_affiliate_threads, list):
        previous_pending_affiliate_threads = []

    if state.get("date") != today:
        state = {
            "date": today,
            "published": {
                "affiliate": 0,
                "community": 0,
                "life": 0,
            },
            "preview": {
                "affiliate": 0,
                "community": 0,
                "life": 0,
            },
            "used_products": {
                "affiliate": [],
                "community": [],
            },
            "published_ids": [],
            "used_topics": state.get("used_topics", [])[-8:]
            if isinstance(state.get("used_topics"), list)
            else [],
            "last_published_at": previous_last_published_at,
            "pending_affiliate_threads": previous_pending_affiliate_threads,
            "community_turn_due": state.get("community_turn_due") is True,
        }

    for group in ("published", "preview"):
        if not isinstance(state.get(group), dict):
            state[group] = {}

        state[group]["affiliate"] = safe_int(state[group].get("affiliate"))
        state[group]["community"] = safe_int(state[group].get("community"))
        state[group]["life"] = safe_int(state[group].get("life"))

    if not isinstance(state.get("used_products"), dict):
        state["used_products"] = {}

    for category in ("affiliate", "community"):
        if not isinstance(state["used_products"].get(category), list):
            state["used_products"][category] = []

    if not isinstance(state.get("used_topics"), list):
        state["used_topics"] = []

    if not isinstance(state.get("published_ids"), list):
        state["published_ids"] = []
    if not isinstance(state.get("pending_affiliate_threads"), list):
        state["pending_affiliate_threads"] = previous_pending_affiliate_threads

    state.setdefault("last_published_at", previous_last_published_at)
    return state


def choose_mode(state):
    counts = state["published"]
    affiliate_count = counts["affiliate"]
    community_count = counts["community"]

    if affiliate_count >= TARGET_AFFILIATE:
        return "community" if community_count < TARGET_COMMUNITY else None

    if community_count >= TARGET_COMMUNITY:
        return "affiliate"

    if state.get("community_turn_due") is True:
        return "community"

    affiliate_progress = affiliate_count / TARGET_AFFILIATE if TARGET_AFFILIATE else 1

    community_progress = community_count / TARGET_COMMUNITY if TARGET_COMMUNITY else 1

    return "affiliate" if affiliate_progress <= community_progress else "community"


def normalize(value):
    return " ".join(re.findall(r"\w+", str(value).casefold()))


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

        missing = [field for field in required if field not in reader.fieldnames]

        if missing:
            raise RuntimeError("Kolum products.csv tiada: " + ", ".join(missing))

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
                rate = float(str(row["Commission Rate"]).strip().rstrip("%"))
                price = float(row["Price"])
            except (ValueError, TypeError):
                continue

            if not all(math.isfinite(number) for number in (value, rate, price)):
                continue

            if sales <= 0 or value <= 0 or price <= 0:
                continue

            if not 0 < rate <= 100:
                continue

            name = str(row.get("Item Name", "")).strip()
            item_id = str(row.get("Item Id", "")).strip()

            if not name or not item_id or retired_topic(name):
                continue

            products.append(
                {
                    "id": item_id,
                    "name": name,
                    "link": link,
                    "sales": sales,
                    "value": value,
                    "rate": rate,
                    "price": price,
                }
            )

    return products


def choose_product(products, used_links, recent_links):
    eligible = [
        item
        for item in products
        if item["link"] not in used_links and item["link"] not in recent_links
    ]

    if not eligible:
        eligible = [item for item in products if item["link"] not in used_links]

    if not eligible:
        return None

    # Prefer unused, eligible products with reviewed images; never reuse a draft.
    with_images = [item for item in eligible if approved_hook_url(item.get("id"))]
    if with_images:
        eligible = with_images

    max_value = max(item["value"] for item in eligible)
    max_sales = max(item["sales"] for item in eligible)
    max_rate = max(item["rate"] for item in eligible)

    for item in eligible:
        item["score"] = (
            0.60 * math.log1p(item["value"]) / math.log1p(max_value)
            + 0.25 * math.log1p(item["sales"]) / math.log1p(max_sales)
            + 0.15 * item["rate"] / max_rate
        )

    top = sorted(
        eligible,
        key=lambda item: item["score"],
        reverse=True,
    )[:10]

    return random.choices(
        top,
        weights=[max(item["score"], 0.01) ** 3 for item in top],
        k=1,
    )[0]


def get_recent_posts(api):
    try:
        return api.get_own_posts(limit=50)
    except ThreadsAPIError as exc:
        raise RuntimeError(
            "Tidak dapat membaca post sendiri. Penerbitan dibatalkan: " + str(exc)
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
    return [str(row.get("text") or "") for row in rows if row.get("text")]


def validate_caption(
    caption, recent, limit, max_lines=None, require_casual=False, require_emoji=False
):
    caption = str(caption or "").strip()

    if retired_topic(caption):
        return "Topik ini sudah dihentikan. Tulis tentang tema lain."

    if not 20 <= len(caption) <= limit:
        return f"Panjang caption {len(caption)} aksara; had 20 hingga {limit}."

    if max_lines is not None and len(caption.splitlines()) > max_lines:
        return f"Caption melebihi had {max_lines} baris."

    if require_emoji and not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", caption):
        return "Post mesti mempunyai sekurang-kurangnya satu emoji yang sesuai."

    if require_casual:
        style_issue = casual_style_issue(caption)
        if style_issue:
            return style_issue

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

        # Reject exact duplicates, but do not mistake related topic wording
        # for copied content. Fuzzy matching is reserved for near-identical
        # longer hooks where a high ratio is meaningful.
        if current_hook == old_hook:
            return "Hook sama dengan post terdahulu."

        if min(len(current_hook), len(old_hook)) >= 40:
            similarity = SequenceMatcher(
                None,
                current_hook,
                old_hook,
            ).ratio()
            if similarity >= 0.93:
                return "Hook terlalu serupa dengan post terdahulu."

    return None


def make_topic(mode, product, life_topic=None):
    if mode == "affiliate":
        return product["name"]

    if life_topic:
        return "Life / Cerita Kehidupan: " + str(life_topic)[:300]

    # Community topics may come from recent external learning or verified own-post analytics.
    learned_topics = []
    for filename, field in (
        ("learning_state.json", "themes"),
        ("affiliate_learning_state.json", "topics"),
    ):
        try:
            data = json.loads(Path(filename).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        sessions = data.get("sessions", []) if isinstance(data, dict) else []
        for session in reversed(sessions if isinstance(sessions, list) else []):
            if not isinstance(session, dict):
                continue
            stamp = str(
                session.get("created_at")
                or session.get("generated_at")
                or session.get("date")
                or ""
            )
            try:
                learned_at = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if learned_at.tzinfo is None:
                    learned_at = learned_at.replace(tzinfo=MY_TZ)
                if now_local() - learned_at.astimezone(MY_TZ) > timedelta(days=7):
                    continue
            except ValueError:
                continue
            values = session.get(field, [])
            if isinstance(values, list):
                learned_topics.extend(str(value).strip() for value in values if str(value).strip())
            if learned_topics:
                break

    try:
        malaysia_state = json.loads(Path("malaysia_topics_state.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        malaysia_state = {}
    if isinstance(malaysia_state, dict):
        stamp = str(malaysia_state.get("generated_at") or "")
        try:
            generated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if generated.tzinfo is None:
                generated = generated.replace(tzinfo=MY_TZ)
            fresh = now_local() - generated.astimezone(MY_TZ) <= timedelta(days=7)
        except (TypeError, ValueError):
            fresh = False
        if fresh and malaysia_state.get("status") in {"completed", "partial"}:
            for item in malaysia_state.get("topics", []):
                if isinstance(item, dict) and item.get("topic"):
                    learned_topics.append("Perbualan Malaysia tentang " + str(item["topic"])[:100])
    unique_topics = [t for t in dict.fromkeys(learned_topics) if not retired_topic(t)]
    if not unique_topics:
        raise RuntimeError(
            "Tiada tema pembelajaran awam daripada pencipta luar dalam 7 hari terakhir. "
            "Post komuniti ditangguhkan sehingga Learning berjaya mengumpul sampel."
        )

    state = load_state()
    used = {normalize(item) for item in state.get("used_topics", [])}
    available = [topic for topic in unique_topics if normalize(topic[:200]) not in used]
    if not available:
        raise RuntimeError("Semua tema terkini sudah digunakan.")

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
        top_posts.append(
            {
                "category": item.get("category", "unknown"),
                "hook_pattern_reference": item.get("hook", "")[:160],
                "views": views,
                "likes": metrics.get("likes", 0),
                "replies": metrics.get("replies", 0),
                "reposts": metrics.get("reposts", 0),
                "weighted_engagements": interactions,
                "engagement_rate": item.get("engagement_rate"),
            }
        )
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
    public_sessions = [
        item
        for item in sessions
        if isinstance(item, dict) and int(item.get("posts_analyzed", 0) or 0) > 0
    ]
    latest_learning = public_sessions[-1] if public_sessions else {}
    own_sessions = [
        item
        for item in sessions
        if isinstance(item, dict) and item.get("source") == "own_threads_insights"
    ]
    latest_own_learning = own_sessions[-1] if own_sessions else {}

    affiliate_learning = {}
    try:
        affiliate_learning = json.loads(
            Path("affiliate_learning_state.json").read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        affiliate_learning = {}
    affiliate_sessions = (
        affiliate_learning.get("sessions", []) if isinstance(affiliate_learning, dict) else []
    )
    latest_affiliate_learning = (
        affiliate_sessions[-1]
        if affiliate_sessions and isinstance(affiliate_sessions[-1], dict)
        else {}
    )

    previous_hooks = [get_hook(item) for item in recent[:20] if get_hook(item)]

    context = {
        "mode": mode,
        "writing_strategy": random.choice(STRATEGIES),
        "previous_hooks_to_avoid": previous_hooks,
        "successful_hooks_from_own_memory": successful_hooks[:10],
        "public_learning_patterns": latest_learning.get("hook_patterns", [])[:8],
        "public_learning_lessons": latest_learning.get("lessons", [])[:8],
        "public_learning_formats": latest_learning.get("formats", [])[:8],
        "public_learning_themes": latest_learning.get("themes", [])[:8],
        "own_learning_patterns": latest_own_learning.get("hook_patterns", [])[:8],
        "own_learning_lessons": latest_own_learning.get("lessons", [])[:8],
        "own_learning_formats": latest_own_learning.get("formats", [])[:8],
        "own_learning_posting_windows": latest_own_learning.get("posting_windows", [])[:5],
        "affiliate_learning_topics": latest_affiliate_learning.get("topics", [])[:8],
        "affiliate_learning_hook_formulas": latest_affiliate_learning.get("hook_formulas", [])[:8],
        "affiliate_content_methods": latest_affiliate_learning.get("content_methods", [])[:8],
        "affiliate_learning_lessons": latest_affiliate_learning.get("affiliate_lessons", [])[:8],
        "affiliate_metrics_to_understand": latest_affiliate_learning.get(
            "metrics_to_understand", []
        )[:8],
        "best_performing_own_posts": top_posts,
        "recent_audience_conversations": [
            {
                "comment": str(item.get("original_comment") or "")[:400],
                "reply": str(item.get("suggested_reply") or "")[:300],
            }
            for item in memory_data.get("replied_posts", [])[-30:]
            if isinstance(item, dict) and item.get("original_comment")
        ],
        "time_in_malaysia": now_local().strftime("%A, %d %B %Y, %I:%M %p"),
        "style": (
            "Rojak Malay-English Malaysia, casual dan natural macam sembang dengan kawan. "
            "Ada vibe Utara ringan (hang/awat/mai/ja/sat bila sesuai), bukan loghat pekat."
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
            "Jangan guna BM baku atau ayat buku; campur Malay-English secara natural dan jangan paksa slang Utara.",
            "Utamakan topik dan format yang menunjukkan interaksi baik dalam data post sendiri.",
            "Gunakan corak pembelajaran awam dan affiliate sebagai inspirasi sahaja; hasilkan ayat dan idea sendiri.",
            "Gunakan dapatan affiliate sebagai idea ujian kandungan, bukan bukti jualan, komisen atau keberkesanan.",
            "Baca komen audiens yang direkodkan untuk kenal pasti soalan, minat dan keraguan sebenar; gunakan corak umum itu untuk post seterusnya tanpa menyalin komen.",
            "Untuk post komuniti, utamakan soalan terbuka dan perbualan natural, termasuk topik membeli-belah dan affiliate; jangan jadikan setiap post iklan.",
            "Jangan salin hook atau caption post lama; cipta variasi baru.",
            "Gunakan waktu prestasi hanya sebagai petunjuk analitik; jangan dakwa waktu terbaik jika sampel tidak mencukupi.",
            "Jangan buat dakwaan yang tiada dalam maklumat produk.",
        ],
    }

    # Older performance snapshots and live replies can still contain retired hooks.
    for key, values in context.items():
        if isinstance(values, list):
            context[key] = [item for item in values if not retired_topic(item)]
    return json.dumps(context, ensure_ascii=False)


def generate_caption(brain, mode, product, recent, life_topic=None, *, selected_topic=None):
    """Research affiliate products first, then generate and validate a short caption."""
    topic = selected_topic or make_topic(mode, product, life_topic=life_topic)
    context = build_context(mode, recent)
    product_data = None

    if mode == "affiliate":
        if not isinstance(product, dict):
            raise GeminiError("Maklumat produk tiada untuk kajian web.")
        researcher = getattr(brain, "research_affiliate_product", None)
        if not callable(researcher):
            raise GeminiError("Fungsi kajian web Gemini tiada. Affiliate post dibatalkan.")
        print("[RESEARCH] Cuba semak produk melalui Google Search sebelum tulis caption...")
        try:
            research_notes = str(researcher(product) or "").strip()
        except GeminiError as exc:
            # Search quota is an optional enrichment, not a hard dependency.
            # Continue only with the supplied listing fields and prohibit
            # unsupported product claims in the generation prompt.
            print(
                "[RESEARCH FALLBACK] Google Search tidak tersedia; "
                "caption akan guna metadata listing sahaja. "
                f"Butiran: {str(exc)[:220]}"
            )
            research_notes = ""
        product_data = {
            "name": str(product.get("name") or ""),
            "price_from_database": product.get("price", ""),
            "commission_rate_from_database": product.get("rate", ""),
            "research_status": (
                "Google Search unavailable. Do not claim specifications, "
                "materials, ratings, reviews, performance, stock or buyer "
                "experience. Use the product name only and write a neutral "
                "curiosity-led caption without unverified benefits."
                if not research_notes
                else "Web research notes follow."
            ),
            "web_research_notes": research_notes[:5000],
        }

    limit = 130 if mode == "affiliate" else 140
    last_reason = ""
    previous_draft = ""

    for attempt in range(1, 4):
        if mode == "affiliate":
            length_rules = (
                "PAGE 1 AFFILIATE: satu ayat pendek, satu baris sahaja; maksimum 130 aksara "
                "dan sasarkan 45-95 aksara. Gaya sembang Malaysia yang sempoi, simple dan menarik. "
                "Fokus satu point yang disokong kajian atau satu soalan relatable. "
                "Jangan cerita panjang, jangan guna bahasa iklan formal, jangan sebut harga, URL "
                "atau CTA membeli. Jangan dakwa pernah beli atau cuba produk."
            )
        else:
            length_rules = (
                "POST BIASA: maksimum 2 baris pendek dan 140 aksara keseluruhan. "
                "Sasarkan 70-120 aksara jika sesuai; satu baris lebih baik jika cukup jelas. "
                "Terus kepada satu idea, pendapat atau soalan yang natural. Jangan beri "
                "mukadimah atau penerangan berjela."
            )

        retry_rules = f"Percubaan {attempt}/3."
        if last_reason:
            retry_rules += (
                f" Sebab draf ditolak: {last_reason} Baiki draf ini. Ambil satu idea saja."
                f" Sasarkan 8–14 patah perkataan dan sertakan satu emoji."
                f"\nDraf untuk disunting: {json.dumps(previous_draft[:500], ensure_ascii=False)}"
            )
        # draft_post limits context length, so keep the current correction first.
        draft_context = (
            f"{retry_rules}\nWAJIB: {length_rules} Jangan masukkan URL, hashtag atau disclosure."
            f"\n\n{context}"
        )
        draft = brain.draft_post(
            topic=topic,
            context=draft_context,
            affiliate_product=product_data,
            life_topic=life_topic,
        ).strip()
        caption = brain.clean_text(draft)

        if mode == "affiliate":
            caption = re.sub(r"https?://\S+", "", caption).strip()
            caption = re.sub(
                r"Dapatkan\s+(?:di\s+)?sini\s*:?",
                "",
                caption,
                flags=re.I,
            ).strip()

        reason = validate_caption(
            caption,
            recent,
            limit,
            max_lines=1 if mode == "affiliate" else 2,
            require_casual=True,
            require_emoji=True,
        )
        if mode == "affiliate" and re.search(
            r"\b(?:affiliate|komisen|commission)\b", caption, re.I
        ):
            reason = "Caption promosi menyebut istilah yang dilarang."

        if not reason:
            return caption, topic

        last_reason = reason
        previous_draft = "" if retired_topic(caption) else caption
        print(f"[GEMINI RETRY] Draf {attempt}/3 ditolak: {reason}")

    raise CaptionValidationError(
        "Gemini gagal menghasilkan caption yang lulus semakan selepas 3 cubaan: " + last_reason
    )


def generate_affiliate_reply(brain, product, page_one):
    """Return the product URL for Page 3 (or a pending legacy link reply)."""
    url = str(product.get("link") or "").strip()
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "s.shopee.com.my"
        or not parsed.path.strip("/")
        or re.search(r"\s", url)
    ):
        raise RuntimeError("Pautan produk tidak sah.")
    return url


def prepare_affiliate_caption(brain, product, recent):
    copy = approved_hook_copy(product.get("id"))
    if not copy:
        raise CaptionValidationError("Gambar atau teks hook belum diluluskan.")
    hook, _ = copy
    reason = ""
    for candidate in dict.fromkeys([hook, *approved_hook_variants(product.get("id"))]):
        reason = validate_caption(
            candidate, recent, 130, max_lines=1, require_casual=True, require_emoji=True
        )
        if not reason:
            return candidate, str(product.get("name") or "affiliate")
        print("[AFFILIATE HOOK] Ditolak:", reason)
    raise CaptionValidationError(reason)


def generate_affiliate_link(brain, product, page_one):
    """Keep the Shopee URL on its own final line."""
    url = generate_affiliate_reply(brain, product, page_one)
    suggestion = affiliate_recommendation(product.get("id"), now_local().date())
    text = f"{suggestion}\n\n{url}"
    if len(text.encode("utf-8")) > 500:
        raise CaptionValidationError("Teks Page 3 terlalu panjang.")
    return text


def publish_pending_reply(api, state, pending, number, parent_id):
    key = "page_two" if number == 2 else "page_three"
    text = str(pending.get(key + "_text") or "").strip()
    if not text:
        raise RuntimeError("Teks Page " + str(number) + " affiliate tidak dijumpai.")
    existing_id = str(pending.get(key + "_id") or "").strip()
    if existing_id:
        return existing_id
    if pending.get("status") == f"page{number}_sending":
        # Check own replies before any retry after a lost publish response.
        own_name = settings.account_username.strip().lstrip("@").casefold()
        for reply in api.get_post_replies(parent_id, limit=100, max_pages=5):
            author = str(reply.get("username") or "").strip().lstrip("@").casefold()
            if author == own_name and str(reply.get("text") or "").strip() == text:
                existing_id = str(reply.get("id") or "").strip()
                if existing_id:
                    break
        # A missing result does not prove that the prior publish failed.
        # Fail closed instead of risking a duplicate reply.
        if not existing_id:
            raise RuntimeError(
                f"Page {number} belum dapat disahkan; semak Threads sebelum retry manual."
            )
    else:
        require_affiliate_window(now_local())
        if number == 2:
            reason = affiliate_copy_issue(text)
            if reason:
                raise CaptionValidationError(reason)
        pending["status"] = f"page{number}_sending"
        save_json(STATE_FILE, state)
        try:
            result = api.create_reply(parent_id, text, affiliate=True)
        except AffiliateWindowClosed as exc:
            if not exc.may_have_published:
                pending["status"] = f"page{number}_ready"
                save_json(STATE_FILE, state)
            raise
        existing_id = str(result.get("id") or "") if isinstance(result, dict) else str(result or "")
        if not existing_id:
            raise RuntimeError(f"Threads tidak mengesahkan Page {number}.")
    pending[key + "_id"] = existing_id
    pending["status"] = f"page{number}_published"
    save_json(STATE_FILE, state)
    return existing_id


def complete_three_page_affiliate(api, state, pending):
    product = pending.get("product")
    root_id = str(pending.get("page_one_id") or "")
    if not root_id or not isinstance(product, dict) or not pending.get("media_attached"):
        raise RuntimeError("Rekod affiliate 3 page tidak lengkap.")
    # Refresh only unsent copy. A sending record must retain the original text
    # so recovery can identify a reply after a lost publish response.
    copy = approved_hook_copy(product.get("id"))
    if copy and not pending.get("page_two_id") and pending.get("status") != "page2_sending":
        pending["page_two_text"] = copy[1]
    if not pending.get("page_three_id") and pending.get("status") != "page3_sending":
        pending["page_three_text"] = generate_affiliate_link(
            None, product, pending.get("page_one_text")
        )
    page2 = publish_pending_reply(api, state, pending, 2, root_id)
    page3 = publish_pending_reply(api, state, pending, 3, page2)
    history = state.setdefault("affiliate_threads", [])
    if not any(str(row.get("page_one_id")) == root_id for row in history if isinstance(row, dict)):
        history.append(
            {
                "product_id": product.get("id"),
                "page_one_id": root_id,
                "page_two_id": page2,
                "page_three_id": page3,
                "format_version": 3,
                "link_in_reply": True,
                "media_attached": True,
                "published_at": pending.get("published_at")
                or now_local().isoformat(timespec="seconds"),
            }
        )
        state["affiliate_threads"] = history[-300:]
        save_json(STATE_FILE, state)
    full_text = (
        pending["page_one_text"]
        + "\n\n[PAGE 2 REPLY]\n"
        + pending["page_two_text"]
        + "\n\n[PAGE 3 REPLY]\n"
        + pending["page_three_text"]
    )
    record_published(
        state, "affiliate", product, root_id, full_text, pending.get("topic") or "affiliate"
    )
    state["pending_affiliate_threads"] = [
        row
        for row in state.get("pending_affiliate_threads", [])
        if str(row.get("page_one_id") or "") != root_id
    ]
    save_json(STATE_FILE, state)
    print(f"[AFFILIATE] Page 1 + Page 2 + Page 3 selesai untuk post {root_id}.")
    return full_text


def complete_pending_affiliate(api, brain, state, pending):
    """Resume new three-page threads or finish an existing legacy two-page thread."""
    require_affiliate_window(now_local())
    if pending.get("format_version") == 3:
        return complete_three_page_affiliate(api, state, pending)
    product = pending.get("product")
    page_one_id = str(pending.get("page_one_id") or "").strip()
    page_one_text = str(pending.get("page_one_text") or "").strip()
    topic = str(
        pending.get("topic")
        or (product.get("name") if isinstance(product, dict) else "")
        or "affiliate"
    ).strip()
    if not isinstance(product, dict) or not page_one_id or not page_one_text:
        raise RuntimeError("Rekod affiliate tertangguh tidak lengkap.")

    if pending.get("status") == "page1_published":
        pending["page_two_text"] = generate_affiliate_reply(brain, product, page_one_text)
        pending["status"] = "page2_ready"
        save_json(STATE_FILE, state)

    page_two_id = str(pending.get("page_two_id") or "").strip()
    page_two_text = str(pending.get("page_two_text") or "").strip()
    if pending.get("status") == "page2_sending":
        # A previous publish may have completed even when the runner lost its response.
        existing = api.get_post_replies(page_one_id, limit=100)
        own_name = settings.account_username.strip().lstrip("@").casefold()
        for item in existing:
            author = str(item.get("username") or "").strip().lstrip("@").casefold()
            if (not author or author == own_name) and str(
                item.get("text") or ""
            ).strip() == page_two_text:
                page_two_id = str(item.get("id") or "").strip()
                if page_two_id:
                    break

    if not page_two_id:
        if pending.get("status") == "page2_sending":
            raise RuntimeError("Page 2 belum dapat disahkan; semak Threads sebelum retry manual.")
        if not page_two_text:
            raise RuntimeError("Teks Page 2 affiliate tidak dijumpai.")
        page_two_text = generate_affiliate_reply(brain, product, page_one_text)
        pending["page_two_text"] = page_two_text
        pending["status"] = "page2_sending"
        save_json(STATE_FILE, state)
        try:
            result = api.create_reply(page_one_id, page_two_text, affiliate=True)
        except AffiliateWindowClosed as exc:
            if not exc.may_have_published:
                pending["status"] = "page2_ready"
                save_json(STATE_FILE, state)
            raise
        page_two_id = str(result.get("id") or "") if isinstance(result, dict) else str(result or "")
        if not page_two_id:
            raise RuntimeError("Threads tidak mengesahkan penerbitan Page 2 affiliate.")

    pending["status"] = "page2_published"
    pending["page_two_id"] = page_two_id
    save_json(STATE_FILE, state)
    affiliate_threads = state.setdefault("affiliate_threads", [])
    if not any(
        str(item.get("page_one_id")) == page_one_id
        for item in affiliate_threads
        if isinstance(item, dict)
    ):
        affiliate_threads.append(
            {
                "product_id": product.get("id"),
                "page_one_id": page_one_id,
                "page_two_id": page_two_id,
                "link_in_reply": True,
                "media_attached": bool(pending.get("media_attached")),
                "published_at": pending.get("published_at")
                or now_local().isoformat(timespec="seconds"),
            }
        )
        state["affiliate_threads"] = affiliate_threads[-300:]
        save_json(STATE_FILE, state)
    published_text = page_one_text + "\n\n[PAGE 2 REPLY]\n" + page_two_text
    record_published(state, "affiliate", product, page_one_id, published_text, topic)
    state["pending_affiliate_threads"] = [
        item
        for item in state.get("pending_affiliate_threads", [])
        if str(item.get("page_one_id") or "") != page_one_id
    ]
    save_json(STATE_FILE, state)
    print(f"[AFFILIATE] Page 1 + Page 2 selesai untuk post {page_one_id}.")
    return published_text


def select_topic_and_hashtags(mode, product, topic):
    """Choose one Threads topic tag and three relevant visible hashtags."""
    source = " ".join(
        [
            str(topic or ""),
            str(product.get("name", "") if isinstance(product, dict) else ""),
        ]
    ).casefold()

    topic_rules = [
        (
            (
                "telefon",
                "gajet",
                "laptop",
                "tablet",
                "charger",
                "earphone",
                "headphone",
                "powerbank",
                "tech",
                "elektronik",
            ),
            "Teknologi",
            ["#Gajet", "#Teknologi", "#Malaysia"],
        ),
        (
            (
                "baju",
                "kasut",
                "seluar",
                "dress",
                "tudung",
                "fashion",
                "fesyen",
                "shirt",
                "sandal",
                "beg",
            ),
            "Fesyen",
            ["#Fesyen", "#GayaHidup", "#Malaysia"],
        ),
        (
            ("skincare", "makeup", "kosmetik", "serum", "lip", "beauty", "kecantikan", "tudung"),
            "Kecantikan dan Penjagaan Diri",
            ["#Kecantikan", "#PenjagaanDiri", "#Malaysia"],
        ),
        (
            (
                "dapur",
                "rumah",
                "storage",
                "organizer",
                "clean",
                "pembersih",
                "perabot",
                "lampu",
                "dekorasi",
            ),
            "Rumah dan Gaya Hidup",
            ["#BarangRumah", "#GayaHidup", "#Malaysia"],
        ),
        (
            ("makanan", "food", "snack", "kopi", "minuman", "masak", "kitchen"),
            "Makanan",
            ["#Makanan", "#FoodMalaysia", "#Malaysia"],
        ),
        (
            ("kerja", "pejabat", "office", "kurier", "parcel", "shipping", "courier"),
            "Kehidupan Harian",
            ["#TipsHarian", "#KehidupanHarian", "#Malaysia"],
        ),
        (
            ("travel", "beg luggage", "suitcase", "hotel", "camping", "outdoor"),
            "Travel",
            ["#TravelMalaysia", "#Travel", "#Malaysia"],
        ),
        (
            ("fitness", "gym", "sport", "sukan", "running", "kasut lari"),
            "Sukan dan Kecergasan",
            ["#Kecergasan", "#Sukan", "#Malaysia"],
        ),
        (
            ("kereta", "motor", "car", "automotif", "tayar"),
            "Automotif",
            ["#Automotif", "#AksesoriKereta", "#Malaysia"],
        ),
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
    post_id = str(post_id)
    if post_id in {str(value) for value in state.get("published_ids", [])}:
        print(f"[STATE] Post {post_id} sudah direkod; elak kiraan berganda.")
        return
    state["published"][mode] += 1
    if mode == "community" and "perbualan" in str(topic).casefold():
        state["published"]["conversation"] = safe_int(state["published"].get("conversation")) + 1
    published_at = now_local().isoformat(timespec="seconds")
    state["last_published_at"] = published_at

    if product:
        used = state["used_products"]["affiliate"]

        if product["link"] not in used:
            used.append(product["link"])

        state["used_products"]["affiliate"] = used[-200:]

    if mode == "community":
        used_topics = state.setdefault("used_topics", [])
        used_topics.append(str(topic)[:200])
        state["used_topics"] = used_topics[-100:]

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
            "created_at": published_at,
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
        raise RuntimeError("THREADS_TOKEN atau THREADS_USER_ID belum ditetapkan.")

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY belum ditetapkan.")

    state = load_state()

    if live_posting_allowed() and state.get("last_published_at"):
        try:
            last_published = datetime.fromisoformat(state["last_published_at"])
            elapsed = (now_local() - last_published).total_seconds()
            remaining = settings.min_post_interval_seconds - elapsed
            if remaining > 0:
                print(
                    "[COOLDOWN] Post terakhir baru diterbitkan. "
                    f"Cuba semula dalam kira-kira {int(remaining)} saat."
                )
                return
        except (TypeError, ValueError):
            print("[WARN] Timestamp post terakhir tidak sah; cooldown diabaikan.")

    print(
        "Rekod post hari ini:",
        json.dumps(state["published"], ensure_ascii=False),
    )

    api = ThreadsAPI()
    brain = AIBrain()
    affiliate_open = affiliate_posting_allowed(now_local())
    if not affiliate_open:
        print("[WAKTU] Affiliate ditahan sehingga 7 pagi waktu Malaysia.")
    pending_threads = state.get("pending_affiliate_threads", [])
    if pending_threads:
        if not live_mode:
            print("[DRY-RUN] Thread affiliate tertangguh akan disambung dalam mod live.")
            return
        if affiliate_open:
            print("[RECOVERY] Menyambung thread affiliate yang belum lengkap.")
            complete_pending_affiliate(api, brain, state, pending_threads[0])
            return
    mode = choose_mode(state)
    if mode == "affiliate" and not affiliate_open:
        mode = "community" if state["published"]["community"] < TARGET_COMMUNITY else None

    if mode is None:
        print("Tiada post layak untuk slot ini; semak kuota harian dan waktu affiliate.")
        return

    if os.getenv("GITHUB_EVENT_NAME", "").strip().lower() == "schedule":
        from smart_scheduler import schedule_decision

        decision = schedule_decision(now=now_local(), affiliate=mode == "affiliate")
        print("[SMART SCHEDULE]", json.dumps(decision, ensure_ascii=False))
        if not decision.get("allowed", False):
            print(
                "[SMART SCHEDULE] Masa ini di luar waktu terbaik berdasarkan analytics sendiri; post ditangguhkan."
            )
            return

    rows = get_recent_posts(api)
    recent = recent_texts(rows)
    recent_links = get_recent_links(rows)

    print("Post sendiri dibaca:", len(rows))

    product = None

    if mode == "affiliate":
        products = []
        for item in load_products():
            if not approved_hook_copy(item.get("id")):
                continue
            try:
                prepare_affiliate_caption(None, item, recent)
            except CaptionValidationError as exc:
                print("[AFFILIATE] Langkau", item["id"], str(exc))
                continue
            products.append(item)

        print("Produk layak dengan gambar diluluskan:", len(products))

        if not products:
            print(
                "[AFFILIATE] Tiada produk layak dengan gambar dan teks yang diluluskan; tiada post dihantar."
            )
            if live_mode and state["published"]["community"] < TARGET_COMMUNITY:
                state["community_turn_due"] = True
                save_json(STATE_FILE, state)
            return

        used_links = set(state["used_products"]["affiliate"])

        product = choose_product(
            products,
            used_links | recent_links,
            recent_links,
        )

        if product is None:
            print("[AFFILIATE] Tiada produk bergambar yang belum digunakan; tiada post dihantar.")
            if live_mode and state["published"]["community"] < TARGET_COMMUNITY:
                state["community_turn_due"] = True
                save_json(STATE_FILE, state)
            return

        print("Produk dipilih:", product["name"])
        print("ID produk:", product["id"])

    life_topic = None
    learned_topic = None
    if mode == "community":
        try:
            learned_topic = make_topic("community", None)
            print("[LEARNING] Topik baharu:", learned_topic)
        except RuntimeError:
            life_topic = choose_life_topic(state)
            print("[CONVERSATION] Tiada sampel luar terkini; guna topik Life:", life_topic)

    print("Jenis post:", mode.upper())

    if live_mode and mode == "community" and state.get("community_turn_due") is True:
        del state["community_turn_due"]
        save_json(STATE_FILE, state)

    try:
        if mode == "affiliate":
            remaining = [item for item in products if item["link"] != product["link"]]
            while True:
                try:
                    caption, topic = prepare_affiliate_caption(brain, product, recent)
                    break
                except CaptionValidationError as exc:
                    print("[AFFILIATE] Hook produk ditolak:", product["id"], str(exc))
                    replacement = choose_product(remaining, used_links | recent_links, recent_links)
                    if replacement is None:
                        raise
                    product = replacement
                    remaining = [item for item in remaining if item["link"] != product["link"]]
                    print("[AFFILIATE] Cuba produk lain:", product["name"])
        else:
            caption, topic = generate_caption(
                brain, mode, product, recent, life_topic=life_topic, selected_topic=learned_topic
            )
    except CaptionValidationError as exc:
        if live_mode and mode == "affiliate" and state["published"]["community"] < TARGET_COMMUNITY:
            state["community_turn_due"] = True
            save_json(STATE_FILE, state)
            print("[GILIRAN] Slot penerbitan seterusnya diberi kepada komuniti.")
        if mode == "affiliate" and str(exc) in (
            "Hook sama dengan post terdahulu.",
            "Hook terlalu serupa dengan post terdahulu.",
        ):
            message = (
                "[AFFILIATE SKIPPED] Semua pilihan hook yang layak ditolak; tiada post dihantar."
            )
            print(message)
            summary = os.getenv("GITHUB_STEP_SUMMARY")
            if summary:
                with open(summary, "a", encoding="utf-8") as file:
                    file.write(f"- {message}\n")
            return
        raise

    topic_tag, _hashtags = select_topic_and_hashtags(
        mode,
        product,
        topic,
    )

    if len(caption) > 500:
        raise RuntimeError("Caption melebihi had 500 aksara.")

    image_url, page_two_text, page_three_text = None, None, None
    if mode == "affiliate":
        image_url = approved_hook_url(product.get("id"))
        approved_copy = approved_hook_copy(product.get("id"))
        if not image_url or not approved_copy:
            raise RuntimeError("Affiliate mesti ada gambar hook diluluskan.")
        page_two_text = approved_copy[1]
        page_three_text = generate_affiliate_link(brain, product, caption)
        if len(page_three_text.encode("utf-8")) > 500:
            raise RuntimeError("Page 3 melebihi had.")
    print("\n========== KANDUNGAN ==========")
    print(caption)
    if mode == "affiliate":
        print("Page 1 gambar:", image_url)
        print("Page 2:", page_two_text)
        print("Page 3:", page_three_text)
    print("================================")
    print("Tag topik:", topic_tag)
    print("Panjang:", len(caption), "/ 500")

    if live_mode:
        print("\nMenghantar post ke Threads...")
        if mode == "affiliate":
            require_affiliate_window(now_local())
            post_id = api.create_image_post(caption, image_url, topic_tag=topic_tag)
        else:
            post_id = api.create_text_post(caption, topic_tag=topic_tag)
        if not post_id:
            raise RuntimeError("Threads tidak mengesahkan penerbitan.")
        published_text = caption
        if mode == "affiliate":
            pending = {
                "page_one_id": str(post_id),
                "page_one_text": caption,
                "topic": topic,
                "product": {
                    key: product.get(key)
                    for key in ("id", "name", "link", "price", "sales", "value", "rate")
                },
                "status": "page1_published",
                "media_attached": True,
                "format_version": 3,
                "page_two_text": page_two_text,
                "page_three_text": page_three_text,
                "published_at": now_local().isoformat(timespec="seconds"),
            }
            state.setdefault("pending_affiliate_threads", []).append(pending)
            state["pending_affiliate_threads"] = state["pending_affiliate_threads"][-20:]
            save_json(STATE_FILE, state)
            published_text = complete_pending_affiliate(api, brain, state, pending)
        else:
            record_published(state, mode, product, str(post_id), published_text, topic)
        print("\nPOST BERJAYA DITERBITKAN!")
        print("Post ID:", post_id)
    else:
        state["preview"][mode] = safe_int(state["preview"].get(mode)) + 1
        if life_topic:
            state["preview"]["life"] = safe_int(state["preview"].get("life")) + 1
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
    except AffiliateWindowClosed as exc:
        print(f"[WAKTU] {exc} Sambung pada slot seterusnya yang layak.")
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
