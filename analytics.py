"""Analytics and feedback learning for Threads AI Autopilot."""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from config import settings

MY_TZ = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parent
LEARNING_FILE = ROOT / "learning_state.json"
HISTORY_FILE = ROOT / "analytics_history.json"
MAX_HISTORY = 90
MAX_SESSIONS = 90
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


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def safe_int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def engagement_score(metrics):
    likes = safe_int(metrics.get("likes"))
    replies = safe_int(metrics.get("replies"))
    reposts = safe_int(metrics.get("reposts"))
    quotes = safe_int(metrics.get("quotes"))
    shares = safe_int(metrics.get("shares"))
    return likes + 2 * replies + 2 * reposts + 2 * quotes + shares


def build_learning(performance, own_posts):
    """Learn only from measured results on the account's own published posts."""
    post_by_id = {
        str(item.get("id")): item
        for item in own_posts
        if isinstance(item, dict) and item.get("id")
    }
    measured = []

    for item in performance:
        if not isinstance(item, dict):
            continue
        metrics = item.get("metrics", {})
        if not isinstance(metrics, dict):
            continue

        views = safe_int(metrics.get("views"))
        score = engagement_score(metrics)
        rate = score / views if views > 0 else None
        own = post_by_id.get(str(item.get("id")), {})
        hook = str(item.get("hook") or "").strip()
        category = str(item.get("category") or "").strip().lower()
        if category not in {"affiliate", "community"}:
            category = str(own.get("mode") or "unknown")
        topic = str(item.get("topic") or own.get("topic") or "")
        if not hook:
            hook = str(own.get("text") or "").splitlines()[0][:200]

        posted_at = (
            item.get("created_at")
            or own.get("created_at")
            or own.get("time")
        )
        posting_hour = None
        if posted_at:
            try:
                parsed_time = datetime.fromisoformat(
                    str(posted_at).replace("Z", "+00:00")
                )
                if parsed_time.tzinfo is None:
                    parsed_time = parsed_time.replace(tzinfo=MY_TZ)
                posting_hour = parsed_time.astimezone(MY_TZ).hour
            except (TypeError, ValueError, OverflowError):
                posting_hour = None

        measured.append({
            "id": str(item.get("id")),
            "hook": hook[:200],
            "category": category,
            "topic": topic[:160],
            "posting_hour": posting_hour,
            "views": views,
            "weighted_engagements": score,
            "engagement_rate": rate,
            "metrics": metrics,
        })

    measured.sort(
        key=lambda row: (
            row["engagement_rate"] is not None,
            row["engagement_rate"] or 0,
            row["weighted_engagements"],
            row["views"],
        ),
        reverse=True,
    )

    # Avoid calling a post successful from a tiny sample.
    qualified = [
        row for row in measured
        if row["views"] >= 20 and row["weighted_engagements"] >= 2
    ]
    top = qualified[:5]

    lessons = []
    if top:
        best = top[0]
        lessons.append(
            "Utamakan pembukaan yang ringkas dan jelas; post terbaik "
            f"setakat ini mencatat kadar engagement berwajaran "
            f"{best['engagement_rate']:.1%} daripada {best['views']} views."
        )
        categories = {}
        for row in qualified:
            categories[row["category"]] = categories.get(row["category"], 0) + 1
        if categories:
            best_category = max(categories, key=categories.get)
            lessons.append(
                f"Kategori {best_category} mempunyai lebih banyak post "
                "yang melepasi ambang prestasi dalam sampel semasa."
            )
    else:
        lessons.append(
            "Belum cukup sampel post dengan sekurang-kurangnya 20 views "
            "dan 2 interaksi berwajaran; terus kumpul data sebelum membuat kesimpulan."
        )

    hook_patterns = [
        {
            "category": row["category"],
            "hook_reference": row["hook"],
            "views": row["views"],
            "engagement_rate": round(row["engagement_rate"], 5),
        }
        for row in top if row["hook"] and row["engagement_rate"] is not None
    ]

    # Recommend posting windows only when at least two measured posts support
    # the same Malaysia-local hour. This avoids overfitting one viral post.
    hourly = {}
    for row in measured:
        hour = row.get("posting_hour")
        rate = row.get("engagement_rate")
        if hour is None or rate is None or row["views"] < 20:
            continue
        bucket = hourly.setdefault(hour, {"rates": [], "posts": 0, "views": 0})
        bucket["rates"].append(rate)
        bucket["posts"] += 1
        bucket["views"] += row["views"]

    def rank_windows(rows):
        grouped = {}
        for row in rows:
            hour = row.get("posting_hour")
            rate = row.get("engagement_rate")
            if hour is None or rate is None or row["views"] < 20:
                continue
            bucket = grouped.setdefault(hour, {"rates": [], "posts": 0, "views": 0})
            bucket["rates"].append(rate)
            bucket["posts"] += 1
            bucket["views"] += row["views"]

        ranked = []
        for hour, bucket in grouped.items():
            if bucket["posts"] < 2:
                continue
            ranked.append({
                "hour": hour,
                "posts": bucket["posts"],
                "average_engagement_rate": round(
                    sum(bucket["rates"]) / len(bucket["rates"]), 5
                ),
                "total_views": bucket["views"],
            })
        ranked.sort(
            key=lambda item: (
                item["average_engagement_rate"],
                item["posts"],
                item["total_views"],
            ),
            reverse=True,
        )
        return ranked[:5]

    posting_windows = rank_windows(measured)
    posting_windows_by_category = {
        category: rank_windows([
            row for row in measured if row.get("category") == category
        ])
        for category in ("affiliate", "community")
    }

    formats = []
    themes = sorted({
        row["topic"] for row in top if row["topic"]
    })[:8]

    return {
        "hook_patterns": hook_patterns,
        "lessons": lessons,
        "formats": formats,
        "themes": themes,
        "posting_windows": posting_windows[:5],
        "posting_windows_by_category": posting_windows_by_category,
        "qualified_posts": len(qualified),
        "measured_posts": len(measured),
        "top_posts": top,
    }, measured


def summarise(
    posts_file=None,
    engagement_file=None,
    reply_file=None,
    memory_file=None,
    state_file=None,
):
    """Build report and persist the next-run learning context."""
    posts_file = posts_file or ROOT / "published_posts.json"
    engagement_file = engagement_file or settings.engagement_state_file
    reply_file = reply_file or settings.own_reply_state_file
    memory_file = memory_file or settings.memory_file
    state_file = state_file or settings.post_state_file

    posts = read_json(posts_file, [])
    engagement = read_json(engagement_file, {"seen": {}})
    replies = read_json(reply_file, {"handled": []})
    memory_data = read_json(memory_file, {})
    post_state = read_json(state_file, {})

    if not isinstance(posts, list):
        posts = []
    if not isinstance(engagement, dict):
        engagement = {"seen": {}}
    if not isinstance(replies, dict):
        replies = {"handled": []}
    if not isinstance(memory_data, dict):
        memory_data = {}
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
        engagement_status[status] = engagement_status.get(status, 0) + 1

    published = post_state.get("published", {})
    preview = post_state.get("preview", {})
    if not isinstance(published, dict):
        published = {}
    if not isinstance(preview, dict):
        preview = {}

    performance = memory_data.get("performance", [])
    own_posts = memory_data.get("posts", [])
    if not isinstance(performance, list):
        performance = []
    if not isinstance(own_posts, list):
        own_posts = []

    learning, measured = build_learning(performance, own_posts)

    totals = {
        "views": 0, "likes": 0, "replies": 0,
        "reposts": 0, "quotes": 0, "shares": 0,
    }
    for item in performance:
        if not isinstance(item, dict):
            continue
        metrics = item.get("metrics", {})
        if not isinstance(metrics, dict):
            continue
        for key in totals:
            value = metrics.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
                totals[key] += value

    # Refresh the persistent own-account successful hooks, preserving the
    # memory.py record format consumed by post.py.
    if learning["top_posts"]:
        memory_learning = memory_data.setdefault("learning", {})
        if not isinstance(memory_learning, dict):
            memory_learning = {}
            memory_data["learning"] = memory_learning
        memory_learning["successful_hooks"] = [
            {
                "hook": row["hook"],
                "score": row["engagement_rate"],
                "category": row["category"],
                "time": now_iso(),
            }
            for row in learning["top_posts"] if row["hook"]
        ][:100]
        memory_learning["topic_scores"] = {
            row["topic"]: row["engagement_rate"]
            for row in learning["top_posts"] if row["topic"]
        }
        write_json(memory_file, memory_data)

    learning_state = read_json(LEARNING_FILE, {"sessions": []})
    if not isinstance(learning_state, dict):
        learning_state = {"sessions": []}
    sessions = learning_state.get("sessions", [])
    if not isinstance(sessions, list):
        sessions = []
    session = {
        "generated_at": now_iso(),
        "source": "own_threads_insights",
        "hook_patterns": learning["hook_patterns"],
        "lessons": learning["lessons"],
        "formats": learning["formats"],
        "themes": learning["themes"],
        "posting_windows": learning["posting_windows"],
        "posting_windows_by_category": learning["posting_windows_by_category"],
        "qualified_posts": learning["qualified_posts"],
        "measured_posts": learning["measured_posts"],
    }
    if sessions and isinstance(sessions[-1], dict):
        if sessions[-1].get("generated_at", "")[:10] == session["generated_at"][:10]:
            sessions[-1] = session
        else:
            sessions.append(session)
    else:
        sessions.append(session)
    learning_state["sessions"] = sessions[-MAX_SESSIONS:]
    write_json(LEARNING_FILE, learning_state)

    # Report only qualified posts; do not rank tiny samples with inflated rates.
    top_posts = [
        {
            "post_id": row["id"],
            "category": row["category"],
            "hook": row["hook"],
            "views": row["views"],
            "likes": safe_int(row["metrics"].get("likes")),
            "replies": safe_int(row["metrics"].get("replies")),
            "reposts": safe_int(row["metrics"].get("reposts")),
            "weighted_engagements": row["weighted_engagements"],
            "engagement_rate": row["engagement_rate"],
        }
        for row in learning["top_posts"]
    ]

    report = {
        "generated_at": now_iso(),
        "date": datetime.now(MY_TZ).strftime("%Y-%m-%d"),
        "posting": {
            "published_affiliate": safe_int(published.get("affiliate")),
            "published_community": safe_int(published.get("community")),
            "preview_affiliate": safe_int(preview.get("affiliate")),
            "preview_community": safe_int(preview.get("community")),
        },
        "engagement": {
            "public_posts_reviewed": len(seen),
            "status_counts": engagement_status,
            "own_comments_handled": len(set(map(str, handled))),
        },
        "learning": {
            "topics_recorded": len(memory_data.get("topic_history", [])),
            "successful_hooks": len(
                memory_data.get("learning", {}).get("successful_hooks", [])
                if isinstance(memory_data.get("learning"), dict) else []
            ),
            "performance_records": len(performance),
            "qualified_posts_for_learning": learning["qualified_posts"],
            "owned_post_metrics_totals": totals,
            "top_posts": top_posts,
            "lessons": learning["lessons"],
            "recommended_posting_windows": learning["posting_windows"],
        },
        "notes": [
            "Preview bukan posting sebenar.",
            "Metrik hanya berdasarkan data yang berjaya direkod.",
            "Data kosong tidak bermaksud prestasi sifar.",
            "Pembelajaran hanya menggunakan post akaun sendiri.",
        ],
    }

    # Append a compact, bounded history so the dashboard/report persists.
    history = read_json(HISTORY_FILE, [])
    if not isinstance(history, list):
        history = []
    history.append(report)
    write_json(HISTORY_FILE, history[-MAX_HISTORY:])

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("[Analytics] learning_state.json dikemas kini untuk pusingan seterusnya.")
    return report


if __name__ == "__main__":
    summarise()
