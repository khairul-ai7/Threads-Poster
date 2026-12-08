"""Reply to replies on our public comments, using official Threads API only.

Scheduled runs are preview-only unless EXTERNAL_REPLY_PREVIEW_ONLY=false and
ENABLE_EXTERNAL_REPLIES=true are both explicitly set.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ai_brain import AIBrain, GeminiError
from config import settings
from threads_api import ThreadsAPI, ThreadsAPIError


STATE_FILE = Path("conversation_reply_state.json")
SUGGESTION_FILE = Path("conversation_reply_suggestions.json")
MAX_PER_RUN = max(0, min(int(os.getenv("MAX_EXTERNAL_REPLIES_PER_RUN", "2")), 5))
MAX_PER_DAY = 100
PREVIEW_ONLY = os.getenv("EXTERNAL_REPLY_PREVIEW_ONLY", "true").strip().lower() not in {"0", "false", "no", "off"}
READ_PERMISSION_CONFIRMED = os.getenv("EXTERNAL_REPLY_READ_PERMISSION_CONFIRMED", "false").strip().lower() in {"1", "true", "yes", "on"}
PUBLISH_PERMISSION_CONFIRMED = os.getenv("EXTERNAL_REPLY_PUBLISH_PERMISSION_CONFIRMED", "false").strip().lower() in {"1", "true", "yes", "on"}
LIVE_ENABLED = (
    not settings.dry_run
    and os.getenv("ENABLE_EXTERNAL_REPLIES", "false").strip().lower() in {"1", "true", "yes", "on"}
    and not PREVIEW_ONLY
    and READ_PERMISSION_CONFIRMED
    and PUBLISH_PERMISSION_CONFIRMED
)
ACCOUNT_USERNAME = settings.account_username.casefold()


def _load(path: Path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, type(default)) else default
    except (OSError, json.JSONDecodeError):
        return default


def _save(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _parent_id(item):
    parent = item.get("replied_to")
    if isinstance(parent, dict):
        return str(parent.get("id") or "")
    if isinstance(parent, str):
        return parent
    return str(item.get("reply_to_id") or "")


def _unsupported_read_error(exc):
    message = str(exc).lower()
    return "http 400" in message and ('"code":100' in message or '"subcode":33' in message or "subcode 33" in message)


def run_conversation_replies(api=None, brain=None):
    print("THREADS EXTERNAL CONVERSATION REPLY")
    print("Mod:", "LIVE" if LIVE_ENABLED else "PREVIEW — tiada balasan dihantar")
    if not READ_PERMISSION_CONFIRMED:
        print("[BLOCKED] Sahkan threads_read_replies dahulu sebelum membaca balasan.")
    if not PUBLISH_PERMISSION_CONFIRMED:
        print("[BLOCKED] Sahkan threads_manage_replies dan threads_content_publish sebelum LIVE.")
    api = api or ThreadsAPI()
    brain = brain or AIBrain()
    state = _load(STATE_FILE, {})
    suggestions = _load(SUGGESTION_FILE, {})
    handled = set(str(x) for x in state.get("handled", []))
    blocked_targets = state.get("blocked_targets", {})
    if not isinstance(blocked_targets, dict):
        blocked_targets = {}
    today = datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).date().isoformat()
    if state.get("daily_date") != today:
        state["daily_date"] = today
        state["daily_sent"] = 0
    sent_today = int(state.get("daily_sent", 0) or 0)

    engagement = _load(Path(settings.engagement_state_file), {})
    seen = engagement.get("seen", {})
    targets = []
    for post_id, record in seen.items():
        if not isinstance(record, dict) or record.get("status") != "published":
            continue
        comment_id = str(record.get("published_reply_id") or "").strip()
        if comment_id:
            targets.append({
                "post_id": str(post_id),
                "comment_id": comment_id,
                "author": str(record.get("author") or ""),
                "post_text": str(record.get("post_text") or ""),
                "permalink": record.get("permalink") or "",
            })

    generated = sent = skipped = failed = blocked = 0
    remaining = max(0, min(MAX_PER_RUN, MAX_PER_DAY - sent_today))
    for target in targets:
        if remaining <= 0:
            break
        previous_block = blocked_targets.get(target["comment_id"], {})
        if isinstance(previous_block, dict):
            checked = float(previous_block.get("checked_at_epoch", 0) or 0)
            if checked and (datetime.now().timestamp() - checked) < 21600:
                blocked += 1
                continue
        try:
            # This endpoint is attempted only for our own published comment ID.
            conversation = api.get_post_replies(target["comment_id"], limit=100)
            blocked_targets.pop(target["comment_id"], None)
        except ThreadsAPIError as exc:
            message = str(exc)[:700]
            if _unsupported_read_error(exc):
                blocked += 1
                blocked_targets[target["comment_id"]] = {
                    "comment_id": target["comment_id"],
                    "post_id": target["post_id"],
                    "author": target["author"],
                    "permalink": target["permalink"],
                    "status": "blocked_access",
                    "read_error": message,
                    "checked_at": datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).isoformat(timespec="seconds"),
                    "checked_at_epoch": datetime.now().timestamp(),
                    "next_check_hours": 6,
                }
                print(f"[BLOCKED] Threads tidak membenarkan bacaan reply ID {target['comment_id']}; disimpan untuk diagnosis dan dicuba semula selepas 6 jam.")
            else:
                failed += 1
                print(f"[WARN] Conversation {target['post_id']} gagal dibaca sementara: {message}")
            continue

        for item in conversation:
            reply_id = str(item.get("id") or "").strip()
            author = str(item.get("username") or "").strip()
            comment = str(item.get("text") or "").strip()
            if not reply_id or not comment or reply_id in handled:
                continue
            if author.casefold() == ACCOUNT_USERNAME:
                continue
            parent_id = _parent_id(item)
            # The /{comment-id}/replies edge is already scoped to this parent.
            # Validate the explicit parent when Meta includes it.
            if parent_id and parent_id != target["comment_id"]:
                continue

            existing = suggestions.get(reply_id, {})
            if isinstance(existing, dict) and existing.get("status") in {"published", "send_failed_no_retry", "skipped"}:
                handled.add(reply_id)
                skipped += 1
                continue

            # Reuse saved previews. Scheduled runs must not regenerate identical
            # suggestions or consume Gemini budget for the same reply repeatedly.
            if isinstance(existing, dict) and existing.get("status") == "preview_ready" and existing.get("suggested_reply"):
                if not LIVE_ENABLED:
                    skipped += 1
                    print(f"[PENDING] Cadangan sedia ada dikekalkan untuk reply {reply_id}; tiada Gemini call baharu.")
                    continue
                draft = str(existing["suggested_reply"]).strip()
            else:
                try:
                    draft = brain.draft_reply(
                        comment,
                        author=author,
                        context=(
                            "Ini ialah balasan pengguna kepada komen awam yang ditulis oleh akaun kami "
                            "pada post creator lain. Post asal: " + target["post_text"][:900] +
                            ". Komen asal kami: " + str(seen[target["post_id"]].get("suggested_reply") or "")[:500] +
                            ". Balas secara natural, relevan dan sambung perbualan. Jangan promosi, "
                            "jangan dakwa pengalaman sendiri dan skip jika konteks tidak jelas."
                        ),
                    ).strip()
                except GeminiError as exc:
                    failed += 1
                    print(f"[WARN] Gemini gagal untuk {reply_id}: {exc}")
                    continue

            record = {
                "reply_id": reply_id,
                "parent_comment_id": target["comment_id"],
                "post_id": target["post_id"],
                "author": author,
                "original_comment": comment[:1500],
                "suggested_reply": draft,
                "status": "preview_ready",
                "observed_at": datetime.now(ZoneInfo("Asia/Kuala_Lumpur")).isoformat(timespec="seconds"),
            }
            if not draft or draft.upper() == "SKIP":
                record["status"] = "skipped"
                handled.add(reply_id)
                skipped += 1
            else:
                generated += 1
                if LIVE_ENABLED:
                    try:
                        published = api.create_reply(reply_id, draft)
                        record["status"] = "published"
                        record["published_reply_id"] = str(published.get("id") or "")
                        handled.add(reply_id)
                        sent += 1
                        sent_today += 1
                        remaining -= 1
                    except (ThreadsAPIError, ValueError) as exc:
                        record["status"] = "send_failed_no_retry"
                        record["send_error"] = str(exc)[:500]
                        handled.add(reply_id)
                        failed += 1
                else:
                    # Preview suggestions remain pending for a later explicitly enabled run.
                    remaining -= 1
            suggestions[reply_id] = record
            print(json.dumps(record, ensure_ascii=False))

    state["handled"] = sorted(handled)[-5000:]
    state["blocked_targets"] = dict(list(blocked_targets.items())[-5000:])
    if len(suggestions) > 5000:
        suggestions = dict(list(suggestions.items())[-5000:])
    state["pending_preview_count"] = sum(
        1 for value in suggestions.values()
        if isinstance(value, dict) and value.get("status") == "preview_ready"
    )
    state["daily_sent"] = sent_today
    _save(STATE_FILE, state)
    _save(SUGGESTION_FILE, suggestions)
    print(f"SELESAI: generated={generated}; sent={sent}; skipped={skipped}; blocked={blocked}; failed={failed}; daily={sent_today}/{MAX_PER_DAY}")


if __name__ == "__main__":
    run_conversation_replies()
