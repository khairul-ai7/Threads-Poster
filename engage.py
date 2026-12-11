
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
from company_context import company_context_text


STATE_FILE = Path(settings.engagement_state_file)
KEYWORDS = list(settings.keywords)

DRY_RUN = settings.dry_run
ENABLE_PUBLIC_COMMENTS = settings.enable_public_comments
MAX_PER_RUN = min(settings.max_comments_per_run, 3)
MAX_PER_DAY = settings.max_comments_per_day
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
    if not isinstance(data["daily_public_comments"], dict):
        data["daily_public_comments"] = {}
    for key in ("discovered_posts", "commented_posts", "activity"):
        if not isinstance(data.get(key), list):
            data[key] = []
    if not isinstance(data.get("last_search"), dict):
        data["last_search"] = {}
    return data


def is_safe_candidate(post):
    if not isinstance(post, dict):
        return False

    text = str(post.get("text") or "").strip()
    post_id = str(post.get("id") or "").strip()
    author = str(post.get("username") or "").strip()

    if len(text) < 20 or not post_id or not author:
        return False

    if post.get("is_reply") is True:
        return False

    lowered = text.casefold()

    if any(term in lowered for term in BLOCK_TERMS):
        return False

    return True


def is_external_author(author, account_username):
    author_key = str(author or "").strip().lstrip("@").casefold()
    own_key = str(account_username or "").strip().lstrip("@").casefold()
    return bool(author_key) and author_key != own_key


def append_record(state, key, item, limit=3000):
    records = state.setdefault(key, [])
    if not isinstance(records, list):
        records = []
    records.append(item)
    state[key] = records[-limit:]


def add_activity(state, status, details=""):
    append_record(state, "activity", {
        "status": str(status)[:60],
        "details": str(details)[:500],
        "time": time.time(),
    }, limit=300)


def run_engagement():
    print("THREADS AI PUBLIC COMMENTER")
    print("Akaun:", settings.account_username)
    print("DRY_RUN:", DRY_RUN)
    print("ENABLE_PUBLIC_COMMENTS:", ENABLE_PUBLIC_COMMENTS)
    live_commenting = public_commenting_allowed()
    print("Mod:", "LIVE — hanya post awam akaun lain" if live_commenting else "cadangan sahaja")

    api = ThreadsAPI()
    brain = AIBrain()
    state = load_state()
    own_username = settings.account_username.strip().lstrip("@").casefold()

    if not KEYWORDS:
        print("Tiada keyword ditetapkan. Tamat.")
        return

    candidates_by_id = {}
    own_result_count = 0
    external_result_count = 0
    search_errors = 0
    search_success_count = 0

    for keyword in KEYWORDS[:8]:
        try:
            results = api.keyword_search(keyword, limit=25, search_type="TOP")
            search_success_count += 1
            print(f"Keyword '{keyword}': {len(results)} hasil diterima.")
        except (ThreadsAPIError, ValueError) as exc:
            search_errors += 1
            print(f"[WARN] Carian '{keyword}' gagal: {exc}")
            continue

        for post in results:
            author = str(post.get("username") or "").strip()
            if not is_external_author(author, own_username):
                if author:
                    own_result_count += 1
                continue

            external_result_count += 1
            post_id = str(post.get("id") or "").strip()
            if not post_id or post_id in state["seen"]:
                continue
            if not is_safe_candidate(post):
                continue

            existing = candidates_by_id.get(post_id)
            if existing is None:
                post["_matched_keywords"] = [keyword]
                candidates_by_id[post_id] = post
            elif keyword not in existing["_matched_keywords"]:
                existing["_matched_keywords"].append(keyword)

    candidates = list(candidates_by_id.values())
    print("Calon post awam daripada akaun lain:", len(candidates))

    access_blocked = (
        not candidates
        and own_result_count > 0
        and external_result_count == 0
    )
    search_failed = search_success_count == 0 and search_errors > 0

    if access_blocked:
        print(
            "[ACCESS BLOCKED] Meta hanya memulangkan post akaun sendiri. "
            "Carian post awam akaun lain memerlukan Advanced Access "
            "untuk permission threads_keyword_search dan token perlu "
            "dibenarkan semula selepas kelulusan."
        )
    elif search_failed:
        print("[ERROR] Semua carian Threads gagal; tiada komen dihantar.")
    elif not candidates:
        print("[INFO] Tiada post awam luar yang layak ditemui; komen tidak dihantar.")

    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    daily_counts = state["daily_public_comments"]
    if daily_counts.get("date") != today:
        daily_counts.clear()
        daily_counts["date"] = today
        daily_counts["count"] = 0
        daily_counts["authors"] = []
    if not isinstance(daily_counts.get("authors"), list):
        daily_counts["authors"] = []

    sent_today = max(0, int(daily_counts.get("count", 0) or 0))
    authors_today = {
        str(author).strip().lstrip("@").casefold()
        for author in daily_counts["authors"]
        if str(author).strip()
    }
    remaining_today = max(0, MAX_PER_DAY - sent_today)
    run_limit = min(MAX_PER_RUN, remaining_today) if live_commenting else MAX_PER_RUN

    print(
        f"Had komen AI: maksimum {MAX_PER_RUN} bagi setiap sesi; "
        f"baki had harian {remaining_today}/{MAX_PER_DAY}."
    )

    author_seen = set()
    suggestions = 0
    skipped = 0
    failed = 0
    sent = 0
    processed = 0

    for post in candidates[:100]:
        if processed >= run_limit:
            break
        if live_commenting and sent_today + sent >= MAX_PER_DAY:
            break

        post_id = str(post.get("id") or "").strip()
        author = str(post.get("username") or "").strip()
        author_key = author.lstrip("@").casefold()

        if not post_id or not is_external_author(author, own_username):
            continue
        if author_key in authors_today:
            state["seen"][post_id] = {
                "author": author,
                "status": "daily_author_limit",
                "checked_at": time.time(),
            }
            continue
        if author_key in author_seen:
            continue

        author_seen.add(author_key)
        processed += 1

        try:
            suggestion = brain.draft_reply(
                post.get("text", ""),
                author=author,
                context=(
                    "Anda menyertai perbualan awam Threads Malaysia. "
                    "Baca keseluruhan teks post dan jawab isi khusus yang benar-benar disebut. "
                    "Tulis rojak Malay-English Malaysia yang casual, bernilai dan natural, dengan vibe Utara ringan. "
                    "Jangan guna komen generik, jangan promosi, jangan minta follow, "
                    "jangan salin komen orang lain dan jangan dakwa pengalaman sendiri. "
                    "Jika ditanya identiti, jujur bahawa Qalesya&Nawra ialah AI. "
                    "Jika post sensitif, mengelirukan, tidak cukup konteks atau tidak sesuai "
                    "untuk balasan awam, pulangkan tepat-tepat SKIP. "
                    "Panduan operasi AI Company (charter aktif mengatasi sejarah lama): "
                    + company_context_text()
                ),
            ).strip()
        except GeminiError as exc:
            failed += 1
            print(f"[WARN] Gemini gagal untuk post {post_id}; akan cuba semula pada sesi lain: {exc}")
            continue

        record = {
            "author": author,
            "keywords": post.get("_matched_keywords", []),
            "permalink": post.get("permalink"),
            "status": "suggestion_skipped",
            "checked_at": time.time(),
        }

        if not suggestion or suggestion.upper() == "SKIP":
            state["seen"][post_id] = record
            skipped += 1
            save_json(STATE_FILE, state)
            continue

        record["status"] = "suggestion_ready"
        record["suggested_reply"] = suggestion[:500]
        append_record(state, "discovered_posts", {
            "id": post_id,
            "author": author,
            "permalink": post.get("permalink"),
            "keywords": post.get("_matched_keywords", []),
            "time": time.time(),
        })

        print(json.dumps({
            "post_id": post_id,
            "author": author,
            "permalink": post.get("permalink"),
            "post_text": str(post.get("text") or "")[:1200],
            "ai_comment": suggestion,
        }, ensure_ascii=False))
        suggestions += 1

        if live_commenting and sent < run_limit:
            last_comment = float(state.get("last_comment_at", 0) or 0)
            wait_seconds = max(0, COOLDOWN - (time.time() - last_comment))
            if wait_seconds > 0:
                print(f"[COOLDOWN] Menunggu {int(wait_seconds)} saat sebelum komen seterusnya.")
                time.sleep(wait_seconds)

            try:
                published = api.create_reply(post_id, suggestion)
                published_id = str(published.get("id") or "")
                if not published_id:
                    raise ThreadsAPIError("Threads tidak mengesahkan ID balasan.")

                record["status"] = "published"
                record["published_reply_id"] = published_id
                sent += 1
                daily_counts["count"] = sent_today + sent
                daily_counts["authors"].append(author_key)
                authors_today.add(author_key)
                state["last_comment_at"] = time.time()

                append_record(state, "commented_posts", {
                    "id": post_id,
                    "author": author,
                    "permalink": post.get("permalink"),
                    "reply_id": published_id,
                    "status": "published",
                    "time": time.time(),
                })
                print(f"[LIVE] Komen AI berjaya dihantar kepada @{author} pada post {post_id}.")
            except (ThreadsAPIError, ValueError) as exc:
                record["status"] = "send_failed_no_retry"
                record["send_error"] = str(exc)[:500]
                failed += 1
                print(f"[WARN] Komen gagal dihantar pada post {post_id}: {exc}")

        state["seen"][post_id] = record
        save_json(STATE_FILE, state)

    status = (
        "external_access_missing" if access_blocked
        else "search_failed" if search_failed
        else "no_external_results" if not candidates and external_result_count == 0
        else "completed"
    )
    state["last_search"] = {
        "status": status,
        "keywords_checked": min(len(KEYWORDS), 8),
        "successful_searches": search_success_count,
        "search_errors": search_errors,
        "own_results": own_result_count,
        "external_results": external_result_count,
        "eligible_candidates": len(candidates),
        "suggestions": suggestions,
        "comments_published": sent,
        "checked_at": datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).isoformat(timespec="seconds"),
    }
    add_activity(
        state,
        status,
        f"own={own_result_count}; external={external_result_count}; "
        f"candidates={len(candidates)}; suggestions={suggestions}; "
        f"published={sent}; errors={search_errors}",
    )
    save_json(STATE_FILE, state)

    print("--------------------------------")
    print("PUBLIC COMMENTER SELESAI")
    print("Post luar diterima:", external_result_count)
    print("Calon layak:", len(candidates))
    print("Cadangan Gemini:", suggestions)
    print("Dilangkau:", skipped)
    print("Gagal:", failed)
    print("Komen berjaya dihantar:", sent)
    print("Jumlah komen hari ini:", sent_today + sent, "/", MAX_PER_DAY)
    print("Status:", "LIVE" if live_commenting else "cadangan sahaja")
    print("--------------------------------")
    return status


if __name__ == "__main__":
    result = run_engagement()
    if result == "external_access_missing":
        message = "Akses carian post awam belum diluluskan. Perlukan Advanced Access threads_keyword_search, reauthorize token dan kemas kini THREADS_TOKEN."
        print("::error::" + message)
        raise SystemExit(message)
    elif result == "search_failed":
        raise SystemExit("Public commenter gagal: " + result)
