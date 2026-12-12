"""Follow-for-follow community post and comment tracker.

Uses only the official Threads Graph API. A "DONE" reply is a claim, not proof
that the author followed the account; the API does not expose individual
follower verification or follow actions.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ai_brain import AIBrain, GeminiError
from config import settings
from state_io import save_json
from threads_api import ThreadsAPI, ThreadsAPIError, ThreadsObjectUnavailable
from writing_style import PUBLIC_VOICE, casual_style_issue

TZ = ZoneInfo("Asia/Kuala_Lumpur")
STATE_FILE = Path("follow_for_follow_state.json")
ENABLED = os.getenv("ENABLE_F4F_AUTOMATION", "false").strip().lower() in {"1", "true", "yes", "on"}
DRY_RUN = os.getenv("DRY_RUN", "true").strip().lower() in {"1", "true", "yes", "on"}
MAX_ACTIVE_DAYS = 7
FOLLOWER_TOPIC_TAG = "Follower Threads"
DONE_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:done|followed|follow\s*back|dah\s*follow|sudah\s*follow|"
    r"done\s*follow|settle|donee|done\s*ya)(?![a-z0-9])",
    re.IGNORECASE,
)


def generate_invitation(brain):
    """Generate a genuinely short Follower Threads invitation with hard validation."""
    prompt = f"""
Tulis SATU post Threads untuk topik Follower Threads.
{PUBLIC_VOICE}

WAJIB:
- Maksimum 2 baris sahaja.
- Maksimum 140 aksara keseluruhan; utamakan satu ayat ringkas.
- WAJIB ada sekurang-kurangnya satu emoji yang sesuai.
- Setiap baris mesti pendek. Tiada perenggan panjang atau penerangan tambahan.
- Ajak orang follow akaun ini dan komen DONE selepas follow.
- Jangan cerita proses dalaman seperti AI, bot, automasi, GitHub atau semakan manual.
- Jangan janji follow-back atau dakwa sudah follow jika belum disahkan.
- Kekalkan nada mesra dan tidak memaksa.
- Jangan guna URL, hashtag, janji pertambahan follower atau dakwaan palsu.
- Jangan ulang ayat contoh bulat-bulat.

Contoh panjang dan gaya yang dikehendaki (cipta ayat sendiri):
Jom tambah geng Threads! Dah follow, komen DONE ya 🤍

Pulangkan teks post sahaja. Jangan sertakan tajuk atau penjelasan.
"""
    last_reason = ""
    for attempt in range(1, 4):
        extra = (
            f"\nPercubaan {attempt}/3."
            if not last_reason
            else f"\nDraf tadi ditolak: {last_reason}. Baiki bahagian itu dan tulis semula."
        )
        draft = brain.clean_text(brain.generate(prompt + extra, temperature=0.65, max_tokens=120))
        text = re.sub(r"\n{2,}", "\n", draft).strip()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not 20 <= len(text) <= 140:
            last_reason = f"jumlah aksara {len(text)}; had 20-140"
        elif len(lines) > 2:
            last_reason = f"terlalu banyak baris ({len(lines)}); maksimum 2"
        elif re.search(
            r"https?://|www\.|#|\b(auto follow|follow automatik|confirm follow back)\b", text, re.I
        ):
            last_reason = "ada URL, hashtag atau janji follow automatik"
        elif not re.search(r"\bDONE\b", text, re.I):
            last_reason = "CTA komen DONE tiada"
        elif not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text):
            last_reason = "emoji wajib tiada"
        elif re.search(
            r"\b(?:ai|gemini|bot|robot|github|automasi|automatik|automated|manual|sistem|api)\b",
            text,
            re.I,
        ):
            last_reason = "butiran operasi dalaman tidak perlu dalam jemputan"
        elif re.search(r"\b(?:follow[\s-]*back|followback|follow\s+balik|fb)\b", text, re.I):
            last_reason = "jangan janjikan follow-back yang belum disahkan"
        elif not re.search(r"\bfollow\b", text, re.I):
            last_reason = "ajakan follow tiada"
        else:
            last_reason = casual_style_issue(text)
            if not last_reason:
                return text
        print(f"[F4F AI RETRY] Draf {attempt}/3 ditolak: {last_reason}")
    raise GeminiError(
        "AI gagal hasilkan post Follower Threads yang pendek selepas 3 cubaan: " + last_reason
    )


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


def save_state(data):
    save_json(STATE_FILE, data)


def normalized_username(value):
    return str(value or "").strip().lstrip("@").casefold()


def looks_like_follow_claim(comment):
    return bool(DONE_PATTERN.search(str(comment or "")))


def publish_daily_post(api, brain, state, today):
    if state.get("last_post_date") == today:
        return
    text = generate_invitation(brain)
    if DRY_RUN or not ENABLED:
        print("[DRY-RUN] Post follow-for-follow disediakan tetapi tidak diterbitkan.")
        print(text)
        return
    post_id = str(api.create_text_post(text, topic_tag=FOLLOWER_TOPIC_TAG) or "")
    if not post_id:
        raise ThreadsAPIError("Threads tidak mengesahkan ID post follow-for-follow.")
    state["posts"].append(
        {
            "post_id": post_id,
            "date": today,
            "text": text,
            "published_at": datetime.now(TZ).isoformat(timespec="seconds"),
        }
    )
    state["posts"] = state["posts"][-MAX_ACTIVE_DAYS:]
    state["last_post_date"] = today
    save_state(state)
    print("[LIVE] Post follow-for-follow diterbitkan:", post_id)


def scan_replies(api, state, own_username):
    seen = set(str(x) for x in state.get("processed_comments", []))
    new_claims = 0
    now = time.time()
    for post in state.get("posts", [])[-MAX_ACTIVE_DAYS:]:
        post_id = str(post.get("post_id") or "")
        if not post_id or post.get("next_reply_check_at", 0) > now:
            continue
        try:
            replies = api.get_post_replies(post_id, limit=100)
        except ThreadsObjectUnavailable:
            post["next_reply_check_at"] = now + 24 * 60 * 60
            print(f"[WARN] Post {post_id} tak boleh dibaca. Cuba semula selepas 24 jam.")
            continue
        except ThreadsAPIError as exc:
            print(f"[WARN] Gagal membaca replies untuk {post_id}: {exc}")
            continue
        post.pop("next_reply_check_at", None)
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
            record.update(
                {
                    "username": username,
                    "latest_comment": comment[:1000],
                    "comment_id": comment_id,
                    "source_post_id": post_id,
                    "claimed_at": str(reply.get("timestamp") or datetime.now(TZ).isoformat()),
                    "status": "follow_claimed_unverified",
                    "follow_verified": False,
                    "follow_back_status": "manual_follow_required",
                    "note": "Komen DONE dikesan. Status follow belum dapat disahkan melalui API rasmi.",
                }
            )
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
    brain = AIBrain()
    profile = api.get_profile()
    own_username = str(profile.get("username") or settings.account_username)
    state = load_state()
    today = datetime.now(TZ).date().isoformat()
    if ENABLED:
        publish_daily_post(api, brain, state, today)
    claims = scan_replies(api, state, own_username)
    save_state(state)
    print("Jumlah akaun dikesan:", len(state["users"]))
    print("Komen DONE baharu:", claims)
    print(
        "Belum disahkan:", sum(1 for u in state["users"].values() if not u.get("follow_verified"))
    )
    print(
        "Nota: tiada tindakan follow automatik; API rasmi tidak menyokong follow/follower verification."
    )


if __name__ == "__main__":
    main()
