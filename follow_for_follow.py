"""Follow-for-follow community post and comment tracker.

Uses only the official Threads Graph API. A "DONE" reply is a claim, not proof
that the author followed the account; the API does not expose individual
follower verification or follow actions.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import settings
from threads_api import ThreadsAPI, ThreadsAPIError

TZ = ZoneInfo("Asia/Kuala_Lumpur")
STATE_FILE = Path("follow_for_follow_state.json")
ENABLED = os.getenv("ENABLE_F4F_AUTOMATION", "false").strip().lower() in {"1", "true", "yes", "on"}
DRY_RUN = os.getenv("DRY_RUN", "true").strip().lower() in {"1", "true", "yes", "on"}
MAX_ACTIVE_DAYS = 7
DONE_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:done|followed|follow\s*back|dah\s*follow|sudah\s*follow|"
    r"done\s*follow|settle|donee|done\s*ya)(?![a-z0-9])",
    re.IGNORECASE,
)
POSTS = [
    "Jom tambah kawan dekat Threads! 🤝 Follow akaun ni, komen DONE bila dah follow. Kita saling support dan kenal kawan baru dekat sini!",
    "Siapa tengah nak grow akaun Threads? Jom support each other. Follow dulu, tinggalkan DONE dekat komen — kita semak dan follow back satu sama lain!",
    "Hai geng Threads! Jom kenal kawan baru. Kalau dah follow, komen DONE. Kita sama-sama meriahkan komuniti ni dengan perbualan yang baik. ❤️",
]


def load_state():
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    state.setdefault("posts", [])
    state.setdefault("users", {})
    state.setdefault("processed_comments", [])
    state.setdefault("last_post_date", "")
    return state


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="f4f-", suffix=".tmp", dir=str(STATE_FILE.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, STATE_FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def normalized_username(value):
    return str(value or "").strip().lstrip("@").casefold()


def looks_like_follow_claim(comment):
    return bool(DONE_PATTERN.search(str(comment or "")))


def publish_daily_post(api, state, today):
    if state.get("last_post_date") == today:
        return
    text = POSTS[len(state.get("posts", [])) % len(POSTS)]
    if DRY_RUN or not ENABLED:
        print("[DRY-RUN] Post follow-for-follow disediakan tetapi tidak diterbitkan.")
        print(text)
        return
    post_id = str(api.create_text_post(text) or "")
    if not post_id:
        raise ThreadsAPIError("Threads tidak mengesahkan ID post follow-for-follow.")
    state["posts"].append({
        "post_id": post_id,
        "date": today,
        "text": text,
        "published_at": datetime.now(TZ).isoformat(timespec="seconds"),
    })
    state["posts"] = state["posts"][-MAX_ACTIVE_DAYS:]
    state["last_post_date"] = today
    save_state(state)
    print("[LIVE] Post follow-for-follow diterbitkan:", post_id)


def scan_replies(api, state, own_username):
    seen = set(str(x) for x in state.get("processed_comments", []))
    new_claims = 0
    for post in state.get("posts", [])[-MAX_ACTIVE_DAYS:]:
        post_id = str(post.get("post_id") or "")
        if not post_id:
            continue
        try:
            replies = api.get_post_replies(post_id, limit=100)
        except ThreadsAPIError as exc:
            print(f"[WARN] Gagal membaca replies untuk {post_id}: {exc}")
            continue
        for reply in replies:
            comment_id = str(reply.get("id") or "")
            username = normalized_username(reply.get("username"))
            comment = str(reply.get("text") or "").strip()
            if not comment_id or comment_id in seen:
                continue
            if not username or username == normalized_username(own_username):
                seen.add(comment_id)
                continue
            if not looks_like_follow_claim(comment):
                continue
            record = state["users"].get(username, {})
            record.update({
                "username": username,
                "latest_comment": comment[:1000],
                "comment_id": comment_id,
                "source_post_id": post_id,
                "claimed_at": str(reply.get("timestamp") or datetime.now(TZ).isoformat()),
                "status": "follow_claimed_unverified",
                "follow_verified": False,
                "follow_back_status": "manual_follow_required",
                "note": "Komen DONE dikesan. Status follow belum dapat disahkan melalui API rasmi.",
            })
            state["users"][username] = record
            seen.add(comment_id)
            new_claims += 1
            print(f"[FOLLOW CLAIM] @{username} — menunggu semakan follow manual.")
    state["processed_comments"] = list(seen)[-10000:]
    return new_claims


def main():
    print("THREADS FOLLOW-FOR-FOLLOW TRACKER")
    print("Enabled:", ENABLED, "| Dry-run:", DRY_RUN)
    if not settings.threads_token or not settings.threads_user_id:
        raise RuntimeError("THREADS_TOKEN dan THREADS_USER_ID diperlukan.")
    api = ThreadsAPI()
    profile = api.get_profile()
    own_username = str(profile.get("username") or settings.account_username)
    state = load_state()
    today = datetime.now(TZ).date().isoformat()
    if ENABLED:
        publish_daily_post(api, state, today)
    claims = scan_replies(api, state, own_username)
    save_state(state)
    print("Jumlah akaun dikesan:", len(state["users"]))
    print("Komen DONE baharu:", claims)
    print("Belum disahkan:", sum(1 for u in state["users"].values() if not u.get("follow_verified")))
    print("Nota: tiada tindakan follow automatik; API rasmi tidak menyokong follow/follower verification.")


if __name__ == "__main__":
    main()
