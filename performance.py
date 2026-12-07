"""Collect performance insights for our own Threads posts."""
from __future__ import annotations

from threads_api import ThreadsAPI, ThreadsAPIError
from memory import memory


def metric_value(item):
    if not isinstance(item, dict):
        return None
    total = item.get("total_value")
    if isinstance(total, dict) and isinstance(total.get("value"), (int, float)):
        return total["value"]
    values = item.get("values")
    if isinstance(values, list) and values:
        first = values[0]
        if isinstance(first, dict) and isinstance(first.get("value"), (int, float)):
            return first["value"]
    value = item.get("value")
    return value if isinstance(value, (int, float)) else None


def main():
    print("THREADS OWN-POST PERFORMANCE COLLECTOR")
    api = ThreadsAPI()
    posts = api.get_own_posts(limit=25)
    stored_posts = memory.load().get("posts", [])
    by_id = {
        str(item.get("id")): item
        for item in stored_posts
        if isinstance(item, dict) and item.get("id")
    }
    collected = 0
    unavailable = 0

    for post in posts:
        post_id = str(post.get("id") or "")
        if not post_id:
            continue
        try:
            try:
                raw = api.get_post_insights(post_id)
            except ThreadsAPIError as full_error:
                print(
                    f"[INFO] Metrik penuh tak tersedia untuk {post_id}; "
                    "cuba metrik interaksi asas."
                )
                try:
                    raw = api.get_post_insights(
                        post_id,
                        metrics=("likes", "replies", "reposts", "quotes"),
                    )
                except ThreadsAPIError:
                    raise full_error
            metrics = {}
            for item in raw:
                name = str(item.get("name") or "").strip().lower()
                value = metric_value(item)
                if name and value is not None and value >= 0:
                    metrics[name] = value
            if not metrics:
                unavailable += 1
                print(f"[INFO] Tiada metrik tersedia untuk post {post_id}.")
                continue
            own = by_id.get(post_id, {})
            text = str(own.get("text") or post.get("text") or "")
            hook = next((line.strip() for line in text.splitlines() if line.strip()), "")[:200]

            # Recover metadata directly from the official Threads post record
            # when older posts are not present in our local publishing memory.
            created_at = (
                own.get("created_at")
                or own.get("time")
                or post.get("timestamp")
                or ""
            )
            topic = str(own.get("topic") or "")
            category = str(own.get("mode") or "").strip().lower()
            if category not in {"affiliate", "community"}:
                category = (
                    "affiliate"
                    if "s.shopee.com.my/" in text
                    else "community"
                )

            memory.record_performance(
                post_id,
                metrics,
                category=category,
                hook=hook,
                topic=topic,
                created_at=created_at,
            )
            collected += 1
            print({
                "post_id": post_id,
                "views": metrics.get("views"),
                "likes": metrics.get("likes"),
                "replies": metrics.get("replies"),
                "reposts": metrics.get("reposts"),
                "quotes": metrics.get("quotes"),
            })
        except ThreadsAPIError as exc:
            unavailable += 1
            print(f"[WARN] Insights tak boleh dibaca untuk {post_id}: {str(exc)[:300]}")

    print("--------------------------------")
    print("Post diperiksa:", len(posts))
    print("Metrik berjaya disimpan:", collected)
    print("Metrik tak tersedia / gagal:", unavailable)
    print("Nota: perlukan permission threads_manage_insights.")
    print("--------------------------------")


if __name__ == "__main__":
    main()
