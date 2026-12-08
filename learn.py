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
from memory import memory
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
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise
        return json.loads(match.group(0), strict=False)


def is_external_post(post, account_username):
    author = str(post.get("username") or "").strip().lstrip("@").casefold()
    own_username = str(account_username or "").strip().lstrip("@").casefold()
    return bool(author) and author != own_username

def run_learning():
    now = datetime.now(MY_TZ)
    slot = "08:00" if now.hour < 12 else ("14:00" if now.hour < 18 else "20:00")
    print("THREADS BATCH LEARNING")
    print("Tarikh Malaysia:", now.date(), "| Sesi:", slot)

    api = ThreadsAPI()
    keywords = list(settings.keywords)[:MAX_KEYWORDS]
    collected = {}
    own_result_count = 0
    external_result_count = 0

    for keyword in keywords:
        try:
            # TOP returns Meta-ranked results; it does not expose verified view/comment totals.
            results = api.keyword_search(keyword, limit=10, search_type="TOP")
            print(f"Keyword '{keyword}': {len(results)} hasil.")
        except (ThreadsAPIError, ValueError) as exc:
            print(f"[WARN] Carian '{keyword}' gagal: {exc}")
            continue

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
        else:
            status = "no_external_results"
            print("Tiada post awam luar diterima; tiada panggilan Gemini digunakan.")
        memory.log("public_post_learning", status, f"slot={slot}; own_results={own_result_count}")
        return

    # Exclude previously analyzed posts from the prompt.
    state = {}
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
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
        return
    if not fresh:
        memory.log("public_post_learning", "no_new_posts", f"slot={slot}")
        print("Tiada sampel baharu; tiada panggilan Gemini.")
        return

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
Maksimum 8 item bagi setiap senarai. Jawapan dalam Bahasa Melayu Malaysia.

POST UNTUK DIANALISIS:
""" + json.dumps(payload, ensure_ascii=False)

    try:
        brain = AIBrain()
        result = extract_json(brain.generate(
            prompt, temperature=0.35, max_tokens=1000
        ))
    except (GeminiError, json.JSONDecodeError, TypeError, ValueError) as exc:
        memory.log("public_post_learning", "gemini_failed", f"slot={slot}; {exc}")
        print("[WARN] Analisis gagal:", exc)
        return

    for theme in result.get("themes", [])[:8]:
        memory.record_topic(str(theme), category="public_learning")
    for hook in result.get("hook_patterns", [])[:8]:
        memory.record_successful_hook(
            str(hook), score=None, category="public_pattern"
        )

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
    save_state(state)
    memory.log(
        "public_post_learning", "completed",
        f"slot={slot}; analyzed={len(fresh)}; gemini_calls=1"
    )
    print(json.dumps(history[-1], ensure_ascii=False, indent=2))
    print("Gemini digunakan hari ini untuk pembelajaran umum:", module_calls + 1, "/ 6")


if __name__ == "__main__":
    run_learning()
