"""Discover Malaysia-relevant Threads topics using the official keyword-search API."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import settings
from state_io import save_json
from threads_api import ThreadsAPI

MY_TZ = timezone(timedelta(hours=8))
STATE_FILE = Path("malaysia_topics_state.json")
MALAYSIA_KEYWORDS = (
    "Malaysia",
    "kerja Malaysia",
    "gaji",
    "makan",
    "Shopee Malaysia",
    "TikTok Shop Malaysia",
    "baju",
    "telefon",
    "kereta",
    "rumah",
    "cuti",
    "sekolah",
    "Penang",
    "Kedah",
    "korang",
)
STOP_WORDS = {
    "yang",
    "untuk",
    "dengan",
    "dari",
    "pada",
    "dalam",
    "aku",
    "saya",
    "korang",
    "hang",
    "kita",
    "mereka",
    "kalau",
    "sebab",
    "boleh",
    "tak",
    "ni",
    "tu",
    "ini",
    "itu",
    "dan",
    "atau",
    "the",
    "and",
    "you",
    "your",
    "thread",
    "threads",
    "malaysia",
    "https",
    "http",
}


def _keywords_from_posts(posts):
    counts = Counter()
    for post in posts:
        text = re.sub(
            r"https?://\S+|www\.\S+|@[\w.]+", " ", str(post.get("text") or ""), flags=re.I
        )
        tokens = re.findall(r"[^\W\d_][\w'-]{2,}", text.casefold())
        # One post is one mention of a topic, even when its author repeats a word.
        unique_tokens = dict.fromkeys(token for token in tokens if token not in STOP_WORDS)
        counts.update(unique_tokens.keys())
    return [{"topic": word, "mentions": count} for word, count in counts.most_common(30)]


def discover(api=None, own_username=None):
    api = api or ThreadsAPI()
    own = (own_username or settings.account_username).lstrip("@").casefold()
    found = []
    seen = set()
    failures = []
    for keyword in MALAYSIA_KEYWORDS:
        try:
            rows = api.keyword_search(keyword, limit=25, search_type="RECENT")
        except Exception as exc:
            failures.append({"keyword": keyword, "error": str(exc)[:240]})
            continue
        for row in rows:
            username = str(row.get("username") or "").lstrip("@").casefold()
            post_id = str(row.get("id") or "")
            body = str(row.get("text") or "").strip()
            if not post_id or not body or username == own or post_id in seen:
                continue
            seen.add(post_id)
            found.append(
                {
                    "id": post_id,
                    "username": username,
                    "text": body[:1200],
                    "keyword": keyword,
                    "timestamp": row.get("timestamp"),
                    "permalink": row.get("permalink"),
                }
            )
    topics = _keywords_from_posts(found)
    status = "completed"
    if failures:
        status = "partial" if found else "failed"
    state = {
        "generated_at": datetime.now(MY_TZ).isoformat(timespec="seconds"),
        "source": "official_threads_keyword_search",
        "market": "Malaysia",
        "status": status,
        "posts_analyzed": len(found),
        "keywords_used": list(MALAYSIA_KEYWORDS),
        "topics": topics,
        "sample_posts": found[:80],
        "failures": failures[:20],
    }
    save_json(STATE_FILE, state)
    print(
        json.dumps(
            {
                "status": status,
                "market": "Malaysia",
                "posts_analyzed": len(found),
                "topics": topics[:10],
                "failed_keywords": len(failures),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not found and failures:
        raise RuntimeError(
            "Malaysia topic discovery gagal; semak Meta Advanced Access untuk threads_keyword_search."
        )
    return state


if __name__ == "__main__":
    discover()
