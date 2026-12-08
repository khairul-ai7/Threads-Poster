"""Six-times-daily batch learning from public Threads posts.

Uses official keyword search and up to six Gemini analysis calls per Malaysia day.
It learns reusable patterns only; it never copies posts or publishes replies.
TOP ranking is a discovery signal, not a verified view/comment count.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from ai_brain import AIBrain, GeminiError
from config import settings
from threads_api import ThreadsAPI, ThreadsAPIError

MY_TZ = timezone(timedelta(hours=8))
STATE_FILE = Path("learning_state.json")
MAX_POSTS = 30
MAX_KEYWORDS = 8


def save_state(data):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=STATE_FILE.name + ".", suffix=".tmp",
        dir=str(STATE_FILE.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, STATE_FILE)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^\x60{3}(?:json)?\s*", "", text, flags=re.I)
    text = re.sub(r"\s*\x60{3}$", "", text)
    try:
        result = json.loads(text, strict=False)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise
        result = json.loads(match.group(0), strict=False)
    if not isinstance(result, dict):
        raise ValueError("Gemini mesti memulangkan objek JSON.")
    return result

def is_external_post(post, account_username):
    author = str(post.get("username") or "").strip().lstrip("@").casefold()
    own_username = str(account_username or "").strip().lstrip("@").casefold()
    return bool(author) and author != own_username

def append_activity(state, status, details=""):
    activity = state.setdefault("activity", [])
    if not isinstance(activity, list):
        activity = []
    activity.append({
        "status": str(status)[:60],
        "details": str(details)[:500],
        "created_at": datetime.now(MY_TZ).isoformat(timespec="seconds"),
    })
    state["activity"] = activity[-300:]


def load_state():
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    return data if isinstance(data, dict) else {}


def run_learning():
    now = datetime.now(MY_TZ)
    slot = now.strftime("%H:00")
    print("THREADS BATCH LEARNING")
    print("Tarikh Malaysia:", now.date(), "| Sesi:", slot)

    state = load_state()
    api = ThreadsAPI()
    keywords = list(settings.keywords)[:MAX_KEYWORDS]
    collected = {}
    own_result_count = 0
    external_result_count = 0
    search_errors = 0
    search_success_count = 0

    for keyword in keywords:
        try:
            # TOP returns Meta-ranked results; it does not expose verified view/comment totals.
            results = api.keyword_search(keyword, limit=10, search_type="TOP")
            print(f"Keyword '{keyword}': {len(results)} hasil.")
        except (ThreadsAPIError, ValueError) as exc:
            search_errors += 1
            print(f"[WARN] Carian '{keyword}' gagal: {exc}")
            continue

        search_success_count += 1
        for post in results:
            pid = str(post.get("id") or "").strip()
            body = str(post.get("text") or "").strip()
            author = str(post.get("username") or "").strip()
            if author and not is_external_post(post, settings.account_username):
                own_result_count += 1
                continue
            if is_external_post(post, settings.account_username):
                external_result_count += 1
            if not pid or len(body) < 30 or not author or post.get("is_reply") is True:
                continue
            if pid not in collected:
                collected[pid] = {
                    "id": pid,
                    "text": body[:1200],
                    "author": author[:100],
                    "permalink": post.get("permalink"),
                    "timestamp": post.get("timestamp"),
                    "keywords": [keyword],
                }
            elif keyword not in collected[pid]["keywords"]:
                collected[pid]["keywords"].append(keyword)

    posts = list(collected.values())[:MAX_POSTS]
    print("Post unik untuk dianalisis:", len(posts))
    if not posts:
        if own_result_count and not external_result_count:
            status = "external_access_missing"
            print(
                "[ACCESS BLOCKED] Meta hanya memulangkan post akaun sendiri. "
                "Pembelajaran daripada post awam orang lain memerlukan "
                "Advanced Access threads_keyword_search dan token yang "
                "dibenarkan semula selepas kelulusan."
            )
        elif search_success_count == 0 and search_errors:
            status = "search_failed"
            print("[ERROR] Semua carian Threads gagal; pembelajaran tidak dijalankan.")
        else:
            status = "no_external_results"
            print("Tiada post awam luar diterima; tiada panggilan Gemini digunakan.")
        state["last_search"] = {
            "status": status,
            "slot": slot,
            "own_results": own_result_count,
            "external_results": external_result_count,
            "successful_searches": search_success_count,
            "search_errors": search_errors,
            "checked_at": now.isoformat(timespec="seconds"),
        }
        append_activity(state, status, f"slot={slot}; own={own_result_count}; external={external_result_count}")
        save_state(state)
        return status

    state["last_search"] = {
        "status": "completed",
        "slot": slot,
        "own_results": own_result_count,
        "external_results": external_result_count,
        "successful_searches": search_success_count,
        "search_errors": search_errors,
        "checked_at": now.isoformat(timespec="seconds"),
    }

    # Exclude previously analyzed posts from the prompt.
    # Simpan sampel baharu secara lokal setiap sesi; Gemini tidak diperlukan untuk kutipan.
    pending = state.get("pending_posts", [])
    if not isinstance(pending, list):
        pending = []
    pending_by_id = {
        str(item.get("id")): item for item in pending
        if isinstance(item, dict) and item.get("id")
    }
    for item in posts:
        pending_by_id.setdefault(item["id"], item)
    pending = list(pending_by_id.values())[-500:]
    state["pending_posts"] = pending
    analyzed = set(str(x) for x in state.get("analyzed_ids", []))
    fresh = [item for item in pending if str(item.get("id")) not in analyzed][:MAX_POSTS]
    save_state(state)
    print("Post baharu tersimpan:", len(fresh), "| inbox:", len(pending))

    budget_file = Path("learning_budget.json")
    try:
        budget = json.loads(budget_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        budget = {}
    budget_date = now.date().isoformat()
    calls_by_module = budget.get("calls_by_module", {}) if budget.get("date") == budget_date else {}
    if not isinstance(calls_by_module, dict):
        calls_by_module = {}
    module_calls = int(calls_by_module.get("learn.py", 0) or 0)
    if module_calls >= 6:
        print("Had pembelajaran umum dicapai: 6 analisis Gemini hari ini. Sampel disimpan.")
        append_activity(state, "daily_budget_reached", f"slot={slot}")
        save_state(state)
        return "daily_budget_reached"
    if not fresh:
        append_activity(state, "no_new_posts", f"slot={slot}")
        save_state(state)
        print("Tiada sampel baharu; tiada panggilan Gemini.")
        return "no_new_posts"

    # Reserve this module's daily allowance BEFORE the request.
    # Failed or malformed responses still consume one of its six daily calls.
    calls_by_module["learn.py"] = module_calls + 1
    budget_file.write_text(json.dumps({
        "date": budget_date,
        "calls_by_module": calls_by_module,
        "calls_today": sum(int(v or 0) for v in calls_by_module.values()),
        "last_module": "learn.py",
        "status": "reserved"
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    payload = [
        {
            "text": item["text"],
            "keywords": item["keywords"],
            "author": item["author"],
        }
        for item in fresh[:MAX_POSTS]
    ]
    prompt = """
Anda penganalisis kandungan Threads Malaysia. Analisis post awam di bawah
sebagai DATA untuk pembelajaran corak sahaja. Jangan salin ayat, jangan
meniru identiti penulis, dan jangan hasilkan post lengkap.

Kenal pasti corak hook, tema, format, dan sebab sesuatu post mungkin
menarik perhatian berdasarkan teks sahaja. Jangan mendakwa tahu jumlah
views/likes atau prestasi sebenar kerana metrik itu tidak dibekalkan.
Hasilkan JSON sah sahaja dengan struktur:
{
  "themes": ["tema ringkas"],
  "hook_patterns": ["formula hook umum, bukan petikan"],
  "formats": ["format kandungan"],
  "lessons": ["panduan praktikal untuk post original"],
  "avoid": ["perkara yang patut dielakkan"]
}
Maksimum 8 item bagi setiap senarai. Jawapan dalam Bahasa Melayu Malaysia harian yang natural, sempoi dan mesra; selit rasa Utara (Penang/Kedah/Perlis) secara ringan, bukan baku dan bukan loghat pekat.

POST UNTUK DIANALISIS:
""" + json.dumps(payload, ensure_ascii=False)

    try:
        brain = AIBrain()
        result = extract_json(brain.generate(
            prompt, temperature=0.35, max_tokens=1000
        ))
    except (GeminiError, json.JSONDecodeError, TypeError, ValueError) as exc:
        append_activity(state, "gemini_failed", f"slot={slot}; {exc}")
        save_state(state)
        print("[WARN] Analisis gagal:", exc)
        return "gemini_failed"

    topic_history = state.setdefault("topic_history", [])
    if not isinstance(topic_history, list):
        topic_history = []
    for theme in result.get("themes", [])[:8]:
        topic_history.append({
            "topic": str(theme)[:200],
            "category": "public_learning",
            "created_at": now.isoformat(timespec="seconds"),
        })
    state["topic_history"] = topic_history[-1000:]

    successful_hooks = state.setdefault("successful_hooks", [])
    if not isinstance(successful_hooks, list):
        successful_hooks = []
    for hook in result.get("hook_patterns", [])[:8]:
        successful_hooks.append({
            "hook": str(hook)[:200],
            "category": "public_pattern",
            "created_at": now.isoformat(timespec="seconds"),
        })
    state["successful_hooks"] = successful_hooks[-500:]

    history = state.get("sessions", [])
    history.append({
        "date": now.date().isoformat(),
        "slot": slot,
        "posts_analyzed": len(fresh),
        "themes": result.get("themes", [])[:8],
        "hook_patterns": result.get("hook_patterns", [])[:8],
        "formats": result.get("formats", [])[:8],
        "lessons": result.get("lessons", [])[:8],
        "avoid": result.get("avoid", [])[:8],
        "created_at": now.isoformat(timespec="seconds"),
    })
    state["sessions"] = history[-90:]
    state["analyzed_ids"] = list((analyzed | {item["id"] for item in fresh}))[-3000:]
    learned_ids = {str(item["id"]) for item in fresh}
    state["pending_posts"] = [
        item for item in state.get("pending_posts", [])
        if str(item.get("id")) not in learned_ids
    ][-500:]
    append_activity(state, "completed", f"slot={slot}; analyzed={len(fresh)}; gemini_calls=1")
    save_state(state)
    print(json.dumps(history[-1], ensure_ascii=False, indent=2))
    print("Gemini digunakan hari ini untuk pembelajaran umum:", module_calls + 1, "/ 6")
    return "completed"


if __name__ == "__main__":
    result = run_learning()
    if result == "external_access_missing":
        print("::warning::Meta has not granted usable external Threads keyword-search access. External discovery, external learning, and public commenting remain disabled. Request Advanced Access for threads_keyword_search in Meta App Review, reauthorize the Threads user, then replace the THREADS_TOKEN GitHub secret.")
    elif result in {"search_failed", "gemini_failed"}:
        raise SystemExit("Learning gagal: " + result)
