"""Read replies to the account's own posts and prepare suggested responses."""
from __future__ import annotations
import json
import os
from pathlib import Path
from threads_api import ThreadsAPI
from ai_brain import AIBrain

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
ENABLE_OWN_REPLIES = os.getenv("ENABLE_OWN_REPLIES", "false").lower() == "true"
STATE_FILE = Path(os.getenv("OWN_REPLY_STATE_FILE", "own_reply_state.json"))

def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"handled": []}

def run_replies():
    api, brain = ThreadsAPI(), AIBrain()
    state = load_state()
    handled = set(state["handled"])
    for own_post in api.get_own_posts(limit=30):
        post_id = own_post.get("id")
        if not post_id:
            continue
        try:
            replies = api.get_post_replies(post_id, limit=50)
        except Exception as exc:
            print(f"[WARN] Tak dapat baca replies untuk {post_id}: {exc}")
            continue
        for item in replies:
            rid = str(item.get("id", ""))
            if not rid or rid in handled:
                continue
            author = item.get("username", "")
            text = item.get("text", "")
            suggestion = brain.draft_reply(text, author=author, context="Balas komen pada post milik akaun ini.")
            print(json.dumps({
                "reply_id": rid, "on_post_id": post_id, "author": author,
                "comment": text, "suggested_reply": suggestion
            }, ensure_ascii=False))
            if suggestion and suggestion.upper() != "SKIP" and not DRY_RUN and ENABLE_OWN_REPLIES:
                try:
                    api.create_reply(rid, suggestion)
                except Exception as exc:
                    print(f"[WARN] Gagal membalas {rid}: {exc}")
            handled.add(rid)
    state["handled"] = list(handled)[-5000:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    run_replies()
