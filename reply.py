
"""Read replies on our own Threads posts and save AI suggestions."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from config import settings, own_replying_allowed
from threads_api import ThreadsAPI, ThreadsAPIError
from ai_brain import AIBrain, GeminiError
from memory import memory


STATE_FILE = Path(settings.own_reply_state_file)
SUGGESTION_FILE = Path("own_reply_suggestions.json")

DRY_RUN = settings.dry_run
ENABLE_OWN_REPLIES = settings.enable_own_replies
MAX_PER_RUN = min(settings.max_replies_per_run, 2)
MAX_PER_DAY = 100  # hard cap: actual replies published per Malaysia day
# Safe by default: require an explicit environment override before live replies.
# Live replies require the workflow to explicitly set OWN_REPLY_PREVIEW_ONLY=false.
PREVIEW_ONLY = os.getenv("OWN_REPLY_PREVIEW_ONLY", "true").strip().lower() not in {"0", "false", "no", "off"}
ACCOUNT_USERNAME = settings.account_username.casefold()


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
        data = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        data = {}

    if not isinstance(data, dict):
        data = {}

    if not isinstance(data.get("handled"), list):
        data["handled"] = []

    return data


def load_suggestions():
    try:
        data = json.loads(
            SUGGESTION_FILE.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        data = {}

    return data if isinstance(data, dict) else {}


def run_replies():
    print("THREADS OWN REPLY ASSISTANT")
    print("Akaun:", settings.account_username)
    print("DRY_RUN:", DRY_RUN)
    print("ENABLE_OWN_REPLIES:", ENABLE_OWN_REPLIES)
    live_replying = own_replying_allowed() and not PREVIEW_ONLY
    print("Preview sahaja:", PREVIEW_ONLY)
    print("Mod:", "LIVE — balasan pada post sendiri" if live_replying else "PREVIEW — tiada komen dihantar")

    api = ThreadsAPI()
    brain = AIBrain()

    state = load_state()
    handled = set(str(item) for item in state["handled"])
    suggestions = load_suggestions()
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    if state.get("daily_reply_date") != today:
        state["daily_reply_date"] = today
        state["daily_reply_count"] = 0
    sent_today = int(state.get("daily_reply_count", 0) or 0)
    print(f"Had balasan harian: {sent_today}/{MAX_PER_DAY}")

    generated = 0
    skipped = 0
    failed = 0
    sent = 0
    processed_this_run = 0
    reused = 0
    posts_with_replies = 0
    total_replies_seen = 0

    own_posts = api.get_own_posts(limit=30)
    print("Post sendiri diperiksa:", len(own_posts))

    stop_due_to_gemini = False

    stored_memory_posts = memory.load().get("posts", [])
    memory_posts_by_id = {
        str(item.get("id")): item
        for item in stored_memory_posts
        if isinstance(item, dict) and item.get("id")
    }

    for own_post in own_posts:
        post_id = str(own_post.get("id") or "")
        if not post_id:
            continue

        root_memory = memory_posts_by_id.get(post_id, {})
        root_text = str(own_post.get("text") or root_memory.get("text") or "").strip()
        root_timestamp = (
            own_post.get("timestamp")
            or own_post.get("created_at")
            or root_memory.get("created_at")
            or root_memory.get("time")
            or ""
        )
        root_permalink = str(
            own_post.get("permalink")
            or root_memory.get("permalink")
            or ""
        )
        root_topic = str(root_memory.get("topic") or own_post.get("topic") or "")
        root_mode = str(root_memory.get("mode") or own_post.get("mode") or "")

        try:
            # /conversation includes nested replies; /replies only returns the first level.
            replies = api.get_post_conversation(
                post_id,
                limit=100,
            )
            total_replies_seen += len(replies)
            if replies:
                posts_with_replies += 1
            print(f"[READ] Post {post_id}: {len(replies)} komen/reply ditemui.")
        except ThreadsAPIError as exc:
            print(
                f"[WARN] Tidak dapat membaca replies "
                f"untuk post {post_id}: {exc}"
            )
            failed += 1
            continue

        # Archive every non-own comment returned by this conversation before
        # applying the AI drafting limit. This gives the dashboard a complete
        # record of the comments actually read, without increasing reply volume.
        for item in replies:
            reply_id = str(item.get("id") or "").strip()
            author = str(item.get("username") or "").strip()
            comment = str(item.get("text") or "").strip()

            if not reply_id or not comment:
                continue
            if author.casefold() == ACCOUNT_USERNAME:
                continue

            existing = suggestions.get(reply_id, {})
            if not isinstance(existing, dict):
                existing = {}

            existing.update({
                "reply_id": reply_id,
                "on_post_id": post_id,
                "author": author or "unknown",
                "original_comment": comment[:1500],
                "comment_timestamp": str(item.get("timestamp") or existing.get("comment_timestamp") or ""),
                "comment_permalink": str(item.get("permalink") or existing.get("comment_permalink") or ""),
                "root_post_text": root_text[:1500],
                "root_post_timestamp": str(root_timestamp),
                "root_post_permalink": root_permalink,
                "root_post_topic": root_topic,
                "root_post_mode": root_mode,
                "observed_at": datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).isoformat(timespec="seconds"),
            })
            existing.setdefault("status", "observed")
            suggestions[reply_id] = existing

        # Drafting and publishing remain capped at MAX_PER_RUN / MAX_PER_DAY.
        # Records over that limit stay archived as "observed" for the next run.
        for item in replies:
            reply_id = str(item.get("id") or "").strip()
            if not reply_id or reply_id in handled:
                continue

            author = str(item.get("username") or "").strip()
            comment = str(item.get("text") or "").strip()

            if author.casefold() == ACCOUNT_USERNAME or not comment:
                handled.add(reply_id)
                skipped += 1
                continue

            existing = suggestions.get(reply_id, {})
            if not isinstance(existing, dict):
                existing = {}

            # Never publish a comment twice, including comments already attempted.
            if existing.get("status") in {"published", "send_failed_no_retry"}:
                handled.add(reply_id)
                skipped += 1
                continue

            if processed_this_run >= MAX_PER_RUN or sent_today + sent >= MAX_PER_DAY:
                continue

            suggestion = str(existing.get("suggested_reply") or "").strip()

            if suggestion and existing.get("status") == "preview_ready":
                reused += 1
            else:
                try:
                    reply_context = (
                        "Ini ialah komen pada post akaun sendiri. "
                        "Konteks post asal: " + (root_text[:1200] or "(teks post tiada)") + ". "
                        "Balas komen berdasarkan konteks post asal dan maksud komen. "
                        "Jika komen bertanya soalan tentang post, jawab hanya berdasarkan maklumat tersedia. "
                        "Gunakan Bahasa Melayu Malaysia yang santai, spesifik, mesra dan natural. "
                        "Jangan reka fakta, pengalaman atau promosi. "
                        "Jika komen tidak memerlukan balasan, pulangkan SKIP."
                    )
                    suggestion = brain.draft_reply(
                        comment,
                        author=author,
                        context=reply_context,
                    ).strip()

                except GeminiError as exc:
                    print(
                        "[WARN] Gemini tidak tersedia. "
                        "Komen ini akan dicuba semula pada run seterusnya."
                    )
                    print(f"Butiran: {exc}")
                    failed += 1
                    stop_due_to_gemini = True
                    break

            processed_this_run += 1

            if not suggestion or suggestion.upper() == "SKIP":
                existing["status"] = "skipped_no_reply"
                existing["skip_reason"] = "AI determined that no reply was needed."
                suggestions[reply_id] = existing
                handled.add(reply_id)
                skipped += 1
                continue

            record = dict(existing)
            record.update({
                "reply_id": reply_id,
                "on_post_id": post_id,
                "author": author or "unknown",
                "original_comment": comment[:1500],
                "suggested_reply": suggestion,
                "status": "preview_ready",
            })

            if live_replying:
                try:
                    published = api.create_reply(reply_id, suggestion)
                    record["status"] = "published"
                    record["published_reply_id"] = str(
                        published.get("id") or ""
                    )
                    sent += 1
                    state['daily_reply_count'] = sent_today + sent
                    print(
                        f"[LIVE] Balasan berjaya dihantar terus kepada "
                        f"komen @{author} (comment ID: {reply_id}) "
                        f"pada post {post_id}."
                    )
                except (ThreadsAPIError, ValueError) as exc:
                    record["status"] = "send_failed_no_retry"
                    record["send_error"] = str(exc)[:500]
                    failed += 1
                    print(f"[WARN] Balasan gagal dihantar: {exc}")

            suggestions[reply_id] = record
            if live_replying:
                handled.add(reply_id)
            generated += 1

            memory.record(
                "replied_posts",
                reply_id,
                {
                    "post_id": post_id,
                    "author": author,
                    "status": record["status"],
                    "comment_timestamp": record.get("comment_timestamp", ""),
                },
            )

            print(json.dumps(record, ensure_ascii=False))

        if stop_due_to_gemini:
            break

    state["handled"] = sorted(handled)[-5000:]

    if len(suggestions) > 1000:
        suggestions = dict(
            list(suggestions.items())[-800:]
        )

    save_json(STATE_FILE, state)
    save_json(SUGGESTION_FILE, suggestions)

    memory.log(
        "own_reply_review",
        "completed",
        (
            f"generated={generated}; skipped={skipped}; "
            f"failed={failed}; processed={processed_this_run}"
        ),
    )

    print("--------------------------------")
    print("OWN REPLY ASSISTANT SELESAI")
    print("Cadangan dijana:", generated)
    print("Dilangkau:", skipped)
    print("Gagal / tertangguh:", failed)
    print("Jumlah diproses:", processed_this_run)
    print("Post yang ada komen:", posts_with_replies)
    print("Jumlah komen/reply dibaca:", total_replies_seen)
    print("Cadangan disimpan:", len(suggestions))
    print("Cadangan sedia ada digunakan:", reused)
    print("Balasan dihantar:", sent)
    print("Mod akhir:", "LIVE" if live_replying else "PREVIEW — tiada balasan dihantar")
    print("--------------------------------")


if __name__ == "__main__":
    run_replies()
