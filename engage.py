
"""Discover top-ranked public Threads posts and join conversations carefully."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from ai_brain import AIBrain, GeminiError
from threads_api import ThreadsAPI, ThreadsAPIError
from config import settings, public_commenting_allowed
from memory import memory


STATE_FILE = Path(settings.engagement_state_file)
KEYWORDS = list(settings.keywords)

DRY_RUN = settings.dry_run
ENABLE_PUBLIC_COMMENTS = settings.enable_public_comments
MAX_PER_RUN = min(settings.max_comments_per_run, 1)
MAX_PER_DAY = 100  # hard cap: actual public comments published per Malaysia day
MAX_REVIEWED_PER_DAY = 100  # unique public posts analysed / comment suggestions considered
COOLDOWN = settings.comment_cooldown_seconds

BLOCK_TERMS = (
    "bunuh diri", "self harm", "suicide",
    "kematian", "kemalangan", "cerai",
    "scam", "pinjaman segera", "ugut",
    "gangguan seksual",
)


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
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}

    if not isinstance(data, dict):
        data = {}

    if not isinstance(data.get("seen"), dict):
        data["seen"] = {}

    data.setdefault("last_comment_at", 0)
    data.setdefault("daily_public_comments", {})
    data.setdefault("daily_candidate_reviews", {})
    if not isinstance(data["daily_candidate_reviews"], dict):
        data["daily_candidate_reviews"] = {}
    if not isinstance(data["daily_public_comments"], dict):
        data["daily_public_comments"] = {}
    return data


def candidate_rejection_reason(post, own_username):
    if not isinstance(post, dict):
        return "invalid_item"

    text = str(post.get("text") or "").strip()
    post_id = str(post.get("id") or "").strip()
    author = str(post.get("username") or "").strip()

    if not post_id:
        return "missing_id"
    if not author:
        return "missing_username"
    if author.casefold() == own_username.casefold():
        return "own_account"
    if len(text) < 12:
        return "text_too_short"
    if post.get("is_reply") is True:
        return "is_reply"

    lowered = text.casefold()
    if any(term in lowered for term in BLOCK_TERMS):
        return "sensitive_or_unsafe_topic"

    return None


def is_safe_candidate(post, own_username=""):
    return candidate_rejection_reason(post, own_username) is None



def select_search_keywords(keywords, state, limit=8):
    """Return a rotating, de-duplicated slice of search terms."""
    unique = []
    known = set()
    for value in keywords:
        keyword = str(value or "").strip()
        marker = keyword.casefold()
        if keyword and marker not in known:
            unique.append(keyword)
            known.add(marker)

    if not unique:
        state["keyword_cursor"] = 0
        return []

    try:
        cursor = int(state.get("keyword_cursor", 0) or 0) % len(unique)
    except (TypeError, ValueError):
        cursor = 0

    count = min(max(1, int(limit)), len(unique))
    selected = [unique[(cursor + offset) % len(unique)] for offset in range(count)]
    state["keyword_cursor"] = (cursor + count) % len(unique)
    return selected


def run_engagement():
    print("THREADS ENGAGEMENT ASSISTANT")
    print("Akaun:", settings.account_username)
    print("DRY_RUN:", DRY_RUN)
    print("ENABLE_PUBLIC_COMMENTS:", ENABLE_PUBLIC_COMMENTS)
    live_commenting = public_commenting_allowed()
    print(
        "Mod:",
        "LIVE AKTIF — komen hanya jika post awam layak ditemui"
        if live_commenting
        else "PREVIEW — tiada komen dihantar",
    )

    api = ThreadsAPI()
    brain = AIBrain()
    state = load_state()

    if not KEYWORDS:
        print("Tiada keyword ditetapkan. Tamat.")
        return

    candidates_by_id = {}
    rejection_counts = {}
    own_username = settings.account_username.strip().lstrip("@").casefold()
    search_result_count = 0
    own_account_results = 0
    external_authors = set()

    # Rotate through a wider set of Malaysian community and affiliate terms.
    # This avoids searching the same five broad terms on every scheduled run.
    search_keywords = select_search_keywords(KEYWORDS, state, limit=8)
    print("Keyword pusingan ini:", ", ".join(search_keywords) or "(tiada)")

    for index, keyword in enumerate(search_keywords):
        # RECENT is used for every term. TOP is an additional source for the
        # first three terms, limiting redundant API calls and stale results.
        search_types = ("RECENT", "TOP") if index < 3 else ("RECENT",)
        for search_type in search_types:
            try:
                results = api.keyword_search(
                    keyword,
                    limit=25,
                    search_type=search_type,
                )
                print(
                    f"Keyword '{keyword}' ({search_type}): "
                    f"{len(results)} hasil diterima."
                )

            except (ThreadsAPIError, ValueError) as exc:
                print(f"[WARN] Carian '{keyword}' ({search_type}) gagal: {exc}")
                continue

            for post in results:
                search_result_count += 1
                post_id = str(post.get("id") or "").strip()

                if not post_id:
                    rejection_counts["missing_id"] = rejection_counts.get("missing_id", 0) + 1
                    continue

                author_key = str(post.get("username") or "").strip().lstrip("@").casefold()
                if author_key == own_username:
                    own_account_results += 1
                    rejection_counts["own_account"] = rejection_counts.get("own_account", 0) + 1
                    continue
                if author_key:
                    external_authors.add(author_key)

                if post_id in state["seen"]:
                    rejection_counts["already_seen"] = rejection_counts.get("already_seen", 0) + 1
                    continue

                reason = candidate_rejection_reason(post, own_username)
                if reason:
                    rejection_counts[reason] = rejection_counts.get(reason, 0) + 1
                    continue

                existing = candidates_by_id.get(post_id)
                if existing is None:
                    post["_matched_keywords"] = [keyword]
                    post["_search_sources"] = [search_type]
                    candidates_by_id[post_id] = post
                else:
                    if keyword not in existing["_matched_keywords"]:
                        existing["_matched_keywords"].append(keyword)
                    if search_type not in existing["_search_sources"]:
                        existing["_search_sources"].append(search_type)

    candidates = list(candidates_by_id.values())

    if search_result_count and own_account_results and not external_authors:
        search_access_status = "own_posts_only"
        print(
            "[DIAGNOSTIC] API berjaya dipanggil tetapi hanya memulangkan post akaun sendiri. "
            "Jika Advanced Access sudah diluluskan, semak token yang digunakan (scope/reauthorization); "
            "kod tidak boleh mengesahkan status kelulusan daripada hasil carian sahaja."
        )
    elif external_authors:
        search_access_status = "public_results_available"
        print(f"[OK] Post daripada {len(external_authors)} akaun luar ditemui.")
    else:
        search_access_status = "no_external_results"
        print(
            "[DIAGNOSTIC] Carian Threads tidak memulangkan post daripada creator luar. "
            "Semak padanan keyword, Advanced Access Meta untuk threads_keyword_search "
            "dan pastikan THREADS_TOKEN telah di-authorize semula selepas permission diluluskan. "
            "Kod tidak boleh meluluskan permission Meta."
        )

    state["search_access"] = {
        "status": search_access_status,
        "checked_at": datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).isoformat(timespec="seconds"),
        "results": search_result_count,
        "own_account_results": own_account_results,
        "external_authors": len(external_authors),
        "required_permission": "threads_keyword_search",
        "next_action": (
            "Perlu kelulusan Advanced Access threads_keyword_search dan token baharu yang di-authorize semula."
            if search_access_status == "own_posts_only"
            else (
                "Tiada post luar ditemui. Semak padanan keyword; jika API hanya pulangkan post sendiri, fungsi komen awam kekal terhad sehingga Advanced Access diluluskan."
                if search_access_status == "no_external_results"
                else ""
            )
        ),
    }

    # Utamakan post terbaru apabila timestamp disediakan oleh Threads.
    candidates.sort(
        key=lambda item: str(item.get("timestamp") or ""),
        reverse=True,
    )
    print("Sebab ditolak:", json.dumps(rejection_counts, ensure_ascii=False))

    print("Calon unik:", len(candidates))

    author_seen = set()
    suggestions = 0
    skipped = 0
    failed = 0
    sent = 0
    attempted_live = 0
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    daily_counts = state["daily_public_comments"]
    if daily_counts.get("date") != today:
        daily_counts.clear()
        daily_counts["date"] = today
        daily_counts["count"] = 0
    sent_today = int(daily_counts.get("count", 0) or 0)
    remaining_today = max(0, MAX_PER_DAY - sent_today)

    review_counts = state["daily_candidate_reviews"]
    if review_counts.get("date") != today:
        review_counts.clear()
        review_counts["date"] = today
        review_counts["count"] = 0
    reviewed_today = int(review_counts.get("count", 0) or 0)
    remaining_reviews = max(0, MAX_REVIEWED_PER_DAY - reviewed_today)
    print(
        f"Had analisis post awam: {remaining_reviews} baki daripada "
        f"{MAX_REVIEWED_PER_DAY} sehari."
    )

    try:
        last_comment_at = float(state.get("last_comment_at", 0) or 0)
    except (TypeError, ValueError):
        last_comment_at = 0.0
    cooldown_remaining = max(
        0,
        int(COOLDOWN - max(0.0, time.time() - last_comment_at)),
    )

    run_limit = (
        min(MAX_PER_RUN, remaining_today)
        if live_commenting and cooldown_remaining == 0
        else 0
    )
    if live_commenting:
        print(f"Had komen: {run_limit} run ini; baki hari ini: {remaining_today}")
        if cooldown_remaining:
            print(f"Cooldown aktif: tunggu {cooldown_remaining}s sebelum komen seterusnya.")

    for post in candidates[:20]:
        if review_counts["count"] >= MAX_REVIEWED_PER_DAY:
            break
        post_id = str(post["id"])
        review_counts["count"] = int(review_counts.get("count", 0) or 0) + 1
        author = str(post.get("username") or "").strip()

        if author.casefold() in author_seen:
            continue

        author_seen.add(author.casefold())

        try:
            suggestion = brain.draft_reply(
                post.get("text", ""),
                author=author,
                context=(
                    "Anda menyertai perbualan awam Malaysia yang ditemui melalui carian Threads. "
                    "Tulis secara santai dan ringkas, spesifik pada isi post. "
                    "Beri reaksi atau pandangan berguna; tanya soalan hanya jika natural. "
                    "Elakkan ayat generik, jangan paksa promosi dan jangan dakwa pengalaman sendiri. "
                    "Jika ditanya identiti, jujur bahawa anda AI Qalesya&Nawra."
                ),
            ).strip()

        except GeminiError as exc:
            failed += 1
            print(f"[WARN] Gemini gagal untuk post {post_id}: {exc}")
            continue

        record = {
            "post_id": post_id,
            "author": author,
            "username": author,
            "post_text": str(post.get("text") or "")[:2000],
            "post_timestamp": str(post.get("timestamp") or ""),
            "keywords": post.get("_matched_keywords", []),
            "search_sources": post.get("_search_sources", []),
            "permalink": post.get("permalink"),
            "status": "suggestion_skipped",
            "checked_at": time.time(),
        }

        if not suggestion or suggestion.upper() == "SKIP":
            state["seen"][post_id] = record
            memory.record(
                "discovered_posts",
                post_id,
                {
                    "author": author,
                    "permalink": post.get("permalink"),
                    "text": record["post_text"],
                    "timestamp": record["post_timestamp"],
                    "keywords": record["keywords"],
                    "search_sources": record["search_sources"],
                    "status": record["status"],
                },
            )
            skipped += 1
            continue

        record["status"] = "suggestion_ready"
        record["suggested_reply"] = suggestion

        print(json.dumps({
            "post_id": post_id,
            "author": author,
            "permalink": post.get("permalink"),
            "matched_keywords": post.get("_matched_keywords", []),
            "post_text": post.get("text", ""),
            "suggested_reply": suggestion,
        }, ensure_ascii=False))

        suggestions += 1

        if live_commenting and run_limit > 0 and attempted_live < run_limit:
            attempted_live += 1
            try:
                published = api.create_reply(post_id, suggestion)
                record["status"] = "published"
                record["published_reply_id"] = str(published.get("id") or "")
                sent += 1
                daily_counts["count"] = sent_today + sent
                state["last_comment_at"] = time.time()
                print(f"[LIVE] Komen dihantar pada post @{author} ({post_id}).")
            except (ThreadsAPIError, ValueError) as exc:
                record["status"] = "send_failed_no_retry"
                record["send_error"] = str(exc)[:500]
                failed += 1
                print(f"[WARN] Komen gagal dihantar pada post {post_id}: {exc}")
        else:
            record["status"] = "suggestion_ready"

        state["seen"][post_id] = record
        memory.record(
            "discovered_posts",
            post_id,
            {
                "author": author,
                "permalink": post.get("permalink"),
                "text": record["post_text"],
                "timestamp": record["post_timestamp"],
                "keywords": record["keywords"],
                "search_sources": record["search_sources"],
                "suggested_reply": record.get("suggested_reply", ""),
                "status": record["status"],
                "published_reply_id": record.get("published_reply_id", ""),
            },
        )

    if len(state["seen"]) > 3000:
        state["seen"] = dict(list(state["seen"].items())[-2000:])

    save_json(STATE_FILE, state)

    memory.log(
        "public_post_discovery",
        "completed",
        (
            f"keywords={len(KEYWORDS)}; search_access={search_access_status}; "
            f"results={search_result_count}; external_authors={len(external_authors)}; "
            f"candidates={len(candidates)}; suggestions={suggestions}; "
            f"skipped={skipped}; failed={failed}"
        ),
    )

    print("--------------------------------")
    print("ENGAGEMENT SELESAI")
    print("Calon post:", len(candidates))
    print("Sebab ditolak:", json.dumps(rejection_counts, ensure_ascii=False))
    print("Cadangan komen:", suggestions)
    print("Dilangkau:", skipped)
    print("Gagal:", failed)
    print("Post awam dianalisis hari ini:", review_counts.get("count", 0), "/", MAX_REVIEWED_PER_DAY)
    print("Komen dihantar:", sent, "/", MAX_PER_DAY, "had harian")
    if not live_commenting:
        final_status = "PREVIEW — tiada komen dihantar"
    elif sent:
        final_status = f"LIVE — {sent} komen berjaya diterbitkan"
    elif search_access_status == "own_posts_only":
        final_status = (
            "TERHALANG OLEH AKSES META — Meta hanya pulangkan post sendiri; "
            "komen awam tidak boleh berjalan tanpa Advanced Access threads_keyword_search"
        )
    elif search_access_status == "no_external_results" and not candidates:
        final_status = (
            "BELUM DAPAT DISAHKAN — tiada post luar diterima oleh API; "
            "tiada komen dihantar dan tiada kejayaan palsu direkod"
        )
    elif not candidates:
        final_status = "TIADA CALON — tiada post awam luar yang layak ditemui"
    else:
        final_status = "LIVE AKTIF — tiada komen diterbitkan dalam run ini"

    print("Status:", final_status)
    print("--------------------------------")


if __name__ == "__main__":
    run_engagement()
