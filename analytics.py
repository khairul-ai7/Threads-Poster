
"""Analytics and learning report for Threads AI Autopilot."""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from config import settings


MY_TZ = timezone(timedelta(hours=8))


def now_iso():
    return datetime.now(MY_TZ).isoformat(timespec="seconds")


def read_json(path, fallback):
    path = Path(path)

    if not path.exists():
        return fallback

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[Analytics] Tidak dapat baca {path}: {exc}")
        return fallback


def safe_int(value):
    try:
        result = int(value)
        return max(0, result)
    except (TypeError, ValueError, OverflowError):
        return 0


def summarise(
    posts_file=None,
    engagement_file=None,
    reply_file=None,
    memory_file=None,
    state_file=None,
):
    """Build a report from local state; does not call external APIs."""
    posts_file = posts_file or Path("published_posts.json")
    engagement_file = engagement_file or settings.engagement_state_file
    reply_file = reply_file or settings.own_reply_state_file
    memory_file = memory_file or settings.memory_file
    state_file = state_file or settings.post_state_file

    posts = read_json(posts_file, [])
    engagement = read_json(engagement_file, {"seen": {}})
    replies = read_json(reply_file, {"handled": []})
    memory = read_json(memory_file, {})
    post_state = read_json(state_file, {})

    if not isinstance(posts, list):
        posts = []

    if not isinstance(engagement, dict):
        engagement = {"seen": {}}

    if not isinstance(replies, dict):
        replies = {"handled": []}

    if not isinstance(memory, dict):
        memory = {}

    if not isinstance(post_state, dict):
        post_state = {}

    seen = engagement.get("seen", {})
    if not isinstance(seen, dict):
        seen = {}

    handled = replies.get("handled", [])
    if not isinstance(handled, list):
        handled = []

    engagement_status = {}

    for item in seen.values():
        if not isinstance(item, dict):
            continue

        status = str(item.get("status", "reviewed"))
        engagement_status[status] = (
            engagement_status.get(status, 0) + 1
        )

    published = post_state.get("published", {})
    preview = post_state.get("preview", {})

    if not isinstance(published, dict):
        published = {}

    if not isinstance(preview, dict):
        preview = {}

    performance = memory.get("performance", [])
    if not isinstance(performance, list):
        performance = []

    totals = {
        "views": 0,
        "likes": 0,
        "replies": 0,
        "reposts": 0,
        "quotes": 0,
        "shares": 0,
    }

    metric_records = 0

    for item in performance:
        if not isinstance(item, dict):
            continue

        metrics = item.get("metrics", {})
        if not isinstance(metrics, dict):
            continue

        if metrics:
            metric_records += 1

        for key in totals:
            value = metrics.get(key)

            if isinstance(value, (int, float)) and value >= 0:
                totals[key] += value

    top_posts = []
    for item in performance:
        if not isinstance(item, dict):
            continue
        metrics = item.get("metrics", {})
        if not isinstance(metrics, dict):
            continue
        top_posts.append({
            "post_id": item.get("id"),
            "category": item.get("category", "unknown"),
            "hook": item.get("hook", ""),
            "views": metrics.get("views"),
            "likes": metrics.get("likes"),
            "replies": metrics.get("replies"),
            "reposts": metrics.get("reposts"),
            "weighted_engagements": item.get("weighted_engagements", 0),
            "engagement_rate": item.get("engagement_rate"),
        })
    top_posts.sort(
        key=lambda item: (
            item.get("engagement_rate") is not None,
            item.get("engagement_rate") or 0,
            item.get("weighted_engagements") or 0,
        ),
        reverse=True,
    )

    report = {
        "generated_at": now_iso(),
        "date": datetime.now(MY_TZ).strftime("%Y-%m-%d"),
        "posting": {
            "published_affiliate": safe_int(
                published.get("affiliate")
            ),
            "published_community": safe_int(
                published.get("community")
            ),
            "preview_affiliate": safe_int(
                preview.get("affiliate")
            ),
            "preview_community": safe_int(
                preview.get("community")
            ),
        },
        "engagement": {
            "public_posts_reviewed": len(seen),
            "status_counts": engagement_status,
            "own_comments_handled": len(set(map(str, handled))),
        },
        "learning": {
            "topics_recorded": len(
                memory.get("topic_history", [])
                if isinstance(memory.get("topic_history"), list)
                else []
            ),
            "successful_hooks": len(
                memory.get("learning", {}).get(
                    "successful_hooks", []
                )
                if isinstance(memory.get("learning"), dict)
                else []
            ),
            "performance_records": metric_records,
            "owned_post_metrics_totals": totals,
            "top_posts": top_posts[:5],
        },
        "notes": [
            "Preview bukan posting sebenar.",
            "Metrik hanya berdasarkan data yang berjaya direkod.",
            "Data kosong tidak bermaksud prestasi sifar.",
            "Tiada data post awam direka atau dianggarkan.",
        ],
    }

    print(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        )
    )

    return report


if __name__ == "__main__":
    summarise()
