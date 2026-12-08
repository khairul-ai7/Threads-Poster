"""Continuous batch learning from public Threads posts.

Uses official keyword search and up to 6 Gemini analysis calls per Malaysia day. It keeps collecting samples between analysis batches.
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
MAX_DAILY_GEMINI_CALLS = 6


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


def clear_external_learning_sessions(state):
    """Clear only public-search learning when Meta returned account-owned posts."""
    sessions = state.get("sessions", []) if isinstance(state, dict) else []
    if not isinstance(sessions, list):
        sessions = []

    # analytics.py stores first-party performance insights in this same file.
    # Keep those sessions; only remove sessions learned from public search.
    preserved = [
        item for item in sessions
        if isinstance(item, dict)
        and item.get("source") == "own_threads_insights"
    ]
    removed = len(sessions) - len(preserved)
    state["sessions"] = preserved
    state["pending_posts"] = []
    return removed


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


def run_learning():
    now = datetime.now(MY_TZ)
    slot = now.strftime("%H:%M")
    print("THREADS BATCH LEARNING")
    print("Tarikh Malaysia:", now.date(), "| Sesi:", slot)

    api = ThreadsAPI()
    keywords = list(settings.keywords)[:MAX_KEYWORDS]
    collected = {}
    own_username = settings.account_username.strip().lstrip("@").casefold()
    search_result_count = 0
    own_account_results = 0
    external_authors = set()

    for keyword in keywords:
        try:
            # TOP returns Meta-ranked results; it does not expose verified view/comment totals.
            results = api.keyword_search(keyword, limit=10, search_type="TOP")
            print(f"Keyword '{keyword}': {len(results)} hasil.")
        except (ThreadsAPIError, ValueError) as exc:
            print(f"[WARN] Carian '{keyword}' gagal: {exc}")
            continue

        for post in results:
            search_result_count += 1
            pid = str(post.get("id") or "").strip()
            body = str(post.get("text") or "").strip()
            author = str(post.get("username") or "").strip().lstrip("@")
            author_key = author.casefold()
            if author_key == own_username:
                own_account_results += 1
                continue
            if author_key:
                external_authors.add(author_key)
            if not pid or not author or len(body) < 30 or post.get("is_reply") is True:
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
    print("Post luar yang unik untuk dianalisis:", len(posts))

    # Keep the search-access diagnosis in the dashboard state.
    state = {}
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    if search_result_count and own_account_results and not external_authors:
        search_access_status = "own_posts_only"
        print(
            "[DIAGNOSTIC] API berjaya dipanggil tetapi hanya memulangkan post akaun sendiri. "
            "Jika Advanced Access sudah diluluskan, semak token yang digunakan (scope/reauthorization); "
            "hasil carian sahaja tidak membuktikan status kelulusan."
        )
    elif external_authors:
        search_access_status = "public_results_available"
    else:
        search_access_status = "no_external_results"
    state["search_access"] = {
        "status": search_access_status,
        "checked_at": now.isoformat(timespec="seconds"),
        "results": search_result_count,
        "own_account_results": own_account_results,
        "external_authors": len(external_authors),
    }
    if not posts:
        if search_access_status == "own_posts_only":
            # Earlier runs could have learned from our own posts while Meta
            # returned only account-owned search results. Remove those sessions
            # so they are not mistaken for external community learning.
            removed_sessions = clear_external_learning_sessions(state)
            print(
                "[RESET] Sesi pembelajaran carian luar dibuang: "
                f"{removed_sessions}; insight analitik post sendiri dikekalkan."
            )
        save_state(state)
        memory.log(
            "public_post_learning",
            search_access_status,
            f"slot={slot}; results={search_result_count}; own={own_account_results}"
        )
        print("Tiada post awam daripada akaun luar; tiada panggilan Gemini digunakan.")
        return

    # Exclude previously analyzed posts from the prompt.
    # Simpan sampel baharu secara lokal setiap sesi; Gemini tidak diperlukan untuk kutipan.
    pending = state.get("pending_posts", [])
    if not isinstance(pending, list):
        pending = []
    pending_by_id = {
        str(item.get("id")): item for item in pending
        if isinstance(item, dict)
        and item.get("id")
        and str(item.get("author") or "").strip().lstrip("@").casefold() not in {"", own_username}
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
    if module_calls >= MAX_DAILY_GEMINI_CALLS:
        print(f"Had pembelajaran umum dicapai: {MAX_DAILY_GEMINI_CALLS} analisis Gemini hari ini. Sampel baharu kekal disimpan.")
        return
    if not fresh:
        memory.log("public_post_learning", "no_new_posts", f"slot={slot}")
        print("Tiada sampel baharu; tiada panggilan Gemini.")
        return

    # Reserve this module's daily allowance BEFORE the request.
    # Failed or malformed responses still consume one of its 24 daily calls.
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
Anda penganalisis pengetahuan dan trend digital untuk Malaysia. Analisis post awam Threads di bawah
sebagai DATA untuk pembelajaran corak sahaja. Skop merangkumi teknologi AI,
produk dan perkembangan teknologi, bisnes, keusahawanan, pemasaran digital,
media sosial, ekonomi pengguna dan pengetahuan umum yang berguna. Jangan salin ayat, jangan
meniru identiti penulis, dan jangan hasilkan post lengkap.

Kenal pasti fakta yang benar-benar dinyatakan, topik, konsep, trend yang
perlu disahkan, corak hook, format dan pengajaran praktikal berdasarkan teks sahaja.
Asingkan fakta, pendapat dan spekulasi. Jangan anggap sesuatu post sebagai sumber
berautoriti atau maklumat terkini yang telah disahkan. Jangan mendakwa tahu jumlah
views/likes atau prestasi sebenar kerana metrik itu tidak dibekalkan.
Hasilkan JSON sah sahaja dengan struktur:
{
  "themes": ["tema ringkas"],
  "hook_patterns": ["formula hook umum, bukan petikan"],
  "formats": ["format kandungan"],
  "lessons": ["panduan praktikal untuk post original"],
  "avoid": ["perkara yang patut dielakkan"],
  "knowledge_notes": ["nota pengetahuan ringkas dengan konteks dan tahap keyakinan"],
  "follow_up_questions": ["perkara yang perlu disemak lanjut"]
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
        "source": "public_threads",
        "date": now.date().isoformat(),
        "slot": slot,
        "posts_analyzed": len(fresh),
        "themes": result.get("themes", [])[:8],
        "hook_patterns": result.get("hook_patterns", [])[:8],
        "formats": result.get("formats", [])[:8],
        "lessons": result.get("lessons", [])[:8],
        "avoid": result.get("avoid", [])[:8],
        "knowledge_notes": result.get("knowledge_notes", [])[:8],
        "follow_up_questions": result.get("follow_up_questions", [])[:8],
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
    print("Gemini digunakan hari ini untuk pembelajaran umum:", module_calls + 1, "/", MAX_DAILY_GEMINI_CALLS)


if __name__ == "__main__":
    run_learning()
