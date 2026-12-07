"""Find relevant public posts and prepare comments. Posting is opt-in and rate-limited."""
from __future__ import annotations
import json
import os
import time
from pathlib import Path
from ai_brain import AIBrain
from threads_api import ThreadsAPI

KEYWORDS = [x.strip() for x in os.getenv("THREADS_KEYWORDS", "Malaysia,kerja,gajet,affiliate").split(",") if x.strip()]
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
ENABLE_PUBLIC_COMMENTS = os.getenv("ENABLE_PUBLIC_COMMENTS", "false").lower() == "true"
MAX_COMMENTS_PER_RUN = int(os.getenv("MAX_PUBLIC_COMMENTS_PER_RUN", "2"))
COOLDOWN_SECONDS = int(os.getenv("COMMENT_COOLDOWN_SECONDS", "180"))
STATE_FILE = Path(os.getenv("ENGAGEMENT_STATE_FILE", "engagement_state.json"))
BLOCK_TERMS = ("bunuh diri", "self harm", "kemalangan", "kematian", "cerai", "scam", "pinjaman segera")

def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"seen": {}, "last_comment_at": 0}

def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

def is_safe_candidate(post):
    text = (post.get("text") or "").strip()
    if len(text) < 20 or post.get("is_reply"):
        return False
    low = text.lower()
    if any(term in low for term in BLOCK_TERMS):
        return False
    if not post.get("id") or not post.get("username"):
        return False
    return True

def run_engagement():
    api = ThreadsAPI()
    brain = AIBrain()
    state = load_state()
    candidates = []
    for keyword in KEYWORDS:
        try:
            posts = api.keyword_search(keyword, limit=25, search_type="RECENT")
        except Exception as exc:
            print(f"[WARN] Search '{keyword}' gagal: {exc}")
            continue
        for post in posts:
            pid = str(post.get("id", ""))
            if pid and pid not in state["seen"] and is_safe_candidate(post):
                post["_matched_keyword"] = keyword
                candidates.append(post)

    # Prioritise posts with enough substance; avoid replying to the same author repeatedly.
    candidates.sort(key=lambda p: len(p.get("text", "")), reverse=True)
    author_seen = set()
    sent = 0
    for post in candidates:
        author = post.get("username", "")
        if author in author_seen:
            continue
        author_seen.add(author)
        reply = brain.draft_reply(post.get("text", ""), author=author)
        pid = str(post["id"])
        state["seen"][pid] = {"author": author, "keyword": post["_matched_keyword"], "status": "reviewed"}
        if not reply or reply.strip().upper() == "SKIP":
            continue
        print(json.dumps({
            "post_id": pid, "author": author, "permalink": post.get("permalink"),
            "matched_keyword": post["_matched_keyword"], "suggested_reply": reply
        }, ensure_ascii=False))
        if DRY_RUN or not ENABLE_PUBLIC_COMMENTS:
            continue
        now = time.time()
        wait = COOLDOWN_SECONDS - (now - float(state.get("last_comment_at", 0)))
        if wait > 0:
            time.sleep(wait)
        if sent >= MAX_COMMENTS_PER_RUN:
            break
        try:
            result = api.create_reply(pid, reply)
            state["seen"][pid]["status"] = "replied"
            state["seen"][pid]["reply_result"] = result
            state["last_comment_at"] = time.time()
            sent += 1
        except Exception as exc:
            state["seen"][pid]["status"] = "reply_failed"
            state["seen"][pid]["error"] = str(exc)
            print(f"[WARN] Reply gagal untuk {pid}: {exc}")
    # Bound state size to prevent unbounded JSON growth.
    if len(state["seen"]) > 3000:
        state["seen"] = dict(list(state["seen"].items())[-2000:])
    save_state(state)
    print(f"Engagement selesai. Cadangan={len(candidates)}, komen dihantar={sent}, dry_run={DRY_RUN}.")

if __name__ == "__main__":
    run_engagement()
