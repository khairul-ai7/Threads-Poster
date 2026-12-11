
"""Read replies on our own Threads posts and save AI suggestions."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from config import settings, own_replying_allowed
from threads_api import ThreadsAPI, ThreadsAPIError
from ai_brain import AIBrain, GeminiError
from memory import memory
from company_context import company_context_text


STATE_FILE = Path(settings.own_reply_state_file)
SUGGESTION_FILE = Path("own_reply_suggestions.json")

DRY_RUN = settings.dry_run
ENABLE_OWN_REPLIES = settings.enable_own_replies
MAX_PER_RUN = min(settings.max_replies_per_run, 2)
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
    live_replying = own_replying_allowed()
    print("Mod:", "LIVE — balasan pada post sendiri" if live_replying else "cadangan sahaja")

    api = ThreadsAPI()
    brain = AIBrain()

    state = load_state()
    handled = set(str(item) for item in state["handled"])
    suggestions = load_suggestions()

    generated = 0
    skipped = 0
    failed = 0
    sent = 0
    processed_this_run = 0

    own_posts = api.get_own_posts(limit=30)
    print("Post sendiri diperiksa:", len(own_posts))

    stop_due_to_gemini = False

    for own_post in own_posts:
        if processed_this_run >= MAX_PER_RUN:
            break

        post_id = str(own_post.get("id") or "")

        if not post_id:
            continue

        try:
            replies = api.get_post_replies(
                post_id,
                limit=50,
            )
        except ThreadsAPIError as exc:
            print(
                f"[WARN] Tidak dapat membaca replies "
                f"untuk post {post_id}: {exc}"
            )
            failed += 1
            continue

        for item in replies:
            if processed_this_run >= MAX_PER_RUN:
                break

            reply_id = str(item.get("id") or "")

            if not reply_id or reply_id in handled:
                continue

            author = str(item.get("username") or "").strip()
            comment = str(item.get("text") or "").strip()

            if author.casefold() == ACCOUNT_USERNAME or not comment:
                handled.add(reply_id)
                skipped += 1
                continue

            try:
                suggestion = brain.draft_reply(
                    comment,
                    author=author,
                    context=(
                        "Ini ialah komen pada post akaun sendiri. "
                        "Balas dengan mesra dan relevan. "
                        "Jangan promosi produk secara paksa. "
                        "Panduan operasi AI Company (charter aktif mengatasi sejarah lama): "
                        + company_context_text()
                    ),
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
                handled.add(reply_id)
                skipped += 1
                continue

            record = {
                "reply_id": reply_id,
                "on_post_id": post_id,
                "author": author,
                "original_comment": comment[:1500],
                "suggested_reply": suggestion,
                "status": "needs_human_review",
            }

            if live_replying:
                try:
                    published = api.create_reply(reply_id, suggestion)
                    record["status"] = "published"
                    record["published_reply_id"] = str(
                        published.get("id") or ""
                    )
                    sent += 1
                    print(
                        f"[LIVE] Balasan berjaya dihantar terus kepada "
                        f"komen @{author} (comment ID: {reply_id}) " 
                        f"pada post {post_id}."
                    )
                except (ThreadsAPIError, ValueError) as exc:
                    record["status"] = "send_failed_retryable"
                    record["send_error"] = str(exc)[:500]
                    failed += 1
                    print(
                        f"[WARN] Balasan gagal dihantar dan tidak ditanda selesai; "
                        f"akan dicuba semula: {exc}"
                    )

            suggestions[reply_id] = record
            # A failed live send must remain eligible on the next run.
            if record["status"] != "send_failed_retryable":
                handled.add(reply_id)
            generated += 1

            memory.record(
                "replied_posts",
                reply_id,
                {
                    "post_id": post_id,
                    "author": author,
                    "status": record["status"],
                    "original_comment": comment[:1500],
                    "suggested_reply": suggestion[:1000],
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
    print("Cadangan disimpan:", len(suggestions))
    print("Balasan dihantar:", sent)
    print("Mod akhir:", "LIVE" if live_replying else "cadangan sahaja")
    print("--------------------------------")


if __name__ == "__main__":
    run_replies()
