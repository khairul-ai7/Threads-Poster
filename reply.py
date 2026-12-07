
"""Read own Threads replies and prepare AI response suggestions."""
from __future__ import annotations

import json
import os
from pathlib import Path

from threads_api import ThreadsAPI
from ai_brain import AIBrain, GeminiError


DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
ENABLE_OWN_REPLIES = (
    os.getenv("ENABLE_OWN_REPLIES", "false").lower() == "true"
)

ACCOUNT_USERNAME = os.getenv(
    "THREADS_USERNAME",
    "qalesyanawra"
).lower()

STATE_FILE = Path(
    os.getenv("OWN_REPLY_STATE_FILE", "own_reply_state.json")
)


def load_state():
    try:
        data = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

        if not isinstance(data, dict):
            return {"handled": []}

        if not isinstance(data.get("handled"), list):
            data["handled"] = []

        return data

    except (OSError, json.JSONDecodeError):
        return {"handled": []}


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(
            state,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


def run_replies():
    api = ThreadsAPI()
    brain = AIBrain()

    state = load_state()
    handled = set(str(x) for x in state["handled"])

    generated = 0
    skipped = 0
    failed = 0
    stop_due_to_gemini = False

    print("Threads AI Reply Assistant")
    print(f"DRY_RUN: {DRY_RUN}")
    print(f"ENABLE_OWN_REPLIES: {ENABLE_OWN_REPLIES}")

    own_posts = api.get_own_posts(limit=30)

    for own_post in own_posts:
        post_id = own_post.get("id")

        if not post_id:
            continue

        try:
            replies = api.get_post_replies(
                post_id,
                limit=50
            )

        except Exception as exc:
            print(
                f"[WARN] Gagal baca replies "
                f"untuk post {post_id}: {exc}"
            )
            failed += 1
            continue

        for item in replies:
            rid = str(item.get("id", ""))

            if not rid or rid in handled:
                continue

            author = (
                item.get("username") or ""
            ).strip()

            comment = (
                item.get("text") or ""
            ).strip()

            # Ignore comments made by our own account.
            if author.lower() == ACCOUNT_USERNAME:
                handled.add(rid)
                skipped += 1
                continue

            if not comment:
                handled.add(rid)
                skipped += 1
                continue

            try:
                suggestion = brain.draft_reply(
                    comment,
                    author=author,
                    context=(
                        "Balas komen pada post milik "
                        "akaun ini. Balasan mesti natural, "
                        "relevan dan tidak spam."
                    )
                )

            except GeminiError as exc:
                print(
                    "[WARN] Gemini tidak tersedia. "
                    "Hentikan proses AI buat sementara."
                )
                print(f"Butiran: {exc}")

                # Do not mark this comment as handled.
                # It can be retried in the next workflow run.
                failed += 1
                stop_due_to_gemini = True
                break

            suggestion = (suggestion or "").strip()

            print(json.dumps({
                "reply_id": rid,
                "on_post_id": post_id,
                "author": author,
                "comment": comment,
                "suggested_reply": suggestion
            }, ensure_ascii=False))

            generated += 1

            if not suggestion or suggestion.upper() == "SKIP":
                handled.add(rid)
                skipped += 1
                continue

            if DRY_RUN or not ENABLE_OWN_REPLIES:
                print(
                    "[DRY RUN] Cadangan sahaja. "
                    "Tiada balasan dihantar."
                )
                handled.add(rid)
                continue

            try:
                api.create_reply(rid, suggestion)

                print(
                    f"[SUCCESS] Balasan dihantar "
                    f"untuk komen {rid}"
                )

                handled.add(rid)

            except Exception as exc:
                print(
                    f"[WARN] Gagal menghantar balasan "
                    f"untuk {rid}: {exc}"
                )
                failed += 1

        if stop_due_to_gemini:
            break

    # Keep the state file from growing indefinitely.
    state["handled"] = list(handled)[-5000:]

    save_state(state)

    print("--------------------------------")
    print("THREADS REPLY ASSISTANT SELESAI")
    print(f"Cadangan dijana: {generated}")
    print(f"Dilangkau: {skipped}")
    print(f"Gagal / tertangguh: {failed}")
    print(f"Gemini unavailable: {stop_due_to_gemini}")
    print(f"Dry run: {DRY_RUN}")
    print("--------------------------------")


if __name__ == "__main__":
    run_replies()
