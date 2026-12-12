"""Collect performance insights for our own Threads posts."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from analytics import MY_TZ
from memory import day_one_window, memory, parse_timestamp
from state_io import save_json
from threads_api import ThreadsAPI, ThreadsAPIError
from topic_policy import retired_topic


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


ACCOUNT_HISTORY = Path(__file__).with_name("account_insights.json")


def shopee_clicks(metric):
    """Read Meta's per-link totals for one requested reporting period."""
    values = metric.get("link_total_values") if metric else None
    if not isinstance(values, list):
        return None
    clicks = {}
    for item in values:
        if not isinstance(item, dict) or not isinstance(item.get("link_url"), str):
            return None
        url = item["link_url"]
        value = item.get("value")
        if type(value) is not int or value < 0:
            return None
        try:
            parsed = urlsplit(url)
            host = parsed.hostname or ""
        except ValueError:
            return None
        if parsed.scheme == "https" and (
            host == "shopee.com.my" or host.endswith(".shopee.com.my")
        ):
            clicks[url] = value
    return clicks


def collect_account_history(api, path=ACCOUNT_HISTORY, now=None):
    now = (now or datetime.now(MY_TZ)).astimezone(MY_TZ)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = midnight - timedelta(days=1)
    try:
        history = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        history = {}
    if not isinstance(history, dict):
        raise ValueError("Invalid account insight history")

    requests = (
        ("followers_count", now, {}),
        (
            "clicks",
            yesterday,
            {"since": int(yesterday.timestamp()), "until": int(midnight.timestamp()) - 1},
        ),
    )
    updated = False
    for metric, day, period in requests:
        try:
            row = api.get_account_insight(metric, **period)
        except ThreadsAPIError:
            print(f"[WARN] Metrik akaun {metric} tidak tersedia.")
            continue
        if metric == "clicks":
            value = shopee_clicks(row)
            field = "shopee_clicks_by_url"
        else:
            value = metric_value(row)
            if type(value) is not int or value < 0:
                value = None
            field = metric
        if value is None:
            print(f"[WARN] Tiada bacaan sah untuk {metric}.")
            continue
        sample = history.setdefault(day.date().isoformat(), {})
        sample[field] = value
        sample[field + "_observed_at"] = now.isoformat(timespec="seconds")
        updated = True
    if updated:
        save_json(path, {day: history[day] for day in sorted(history)[-90:]})
    return history


def main():
    print("THREADS OWN-POST PERFORMANCE COLLECTOR")
    api = ThreadsAPI()
    posts = api.get_own_posts(limit=50)
    now = datetime.now(MY_TZ)
    stored_posts = memory.load().get("posts", [])
    by_id = {
        str(item.get("id")): item
        for item in stored_posts
        if isinstance(item, dict) and item.get("id")
    }
    collected = 0
    unavailable = 0

    for index, post in enumerate(posts):
        if index >= 25 and not day_one_window(parse_timestamp(post.get("timestamp")), now):
            continue
        post_id = str(post.get("id") or "")
        if not post_id or retired_topic(post.get("text")):
            continue
        try:
            try:
                raw = api.get_post_insights(post_id)
            except ThreadsAPIError as full_error:
                print(
                    f"[INFO] Metrik penuh tak tersedia untuk {post_id}; cuba metrik interaksi asas."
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
            created_at = post.get("timestamp") or own.get("created_at") or own.get("time") or ""
            topic = str(own.get("topic") or "")
            category = str(own.get("mode") or "").strip().lower()
            if category not in {"affiliate", "community"}:
                category = "affiliate" if "s.shopee.com.my/" in text else "community"

            memory.record_performance(
                post_id,
                metrics,
                category=category,
                hook=hook,
                topic=topic,
                created_at=created_at,
                observed_text=post.get("text"),
            )
            collected += 1
            print(
                {
                    "post_id": post_id,
                    "views": metrics.get("views"),
                    "likes": metrics.get("likes"),
                    "replies": metrics.get("replies"),
                    "reposts": metrics.get("reposts"),
                    "quotes": metrics.get("quotes"),
                }
            )
        except ThreadsAPIError as exc:
            unavailable += 1
            print(f"[WARN] Insights tak boleh dibaca untuk {post_id}: {str(exc)[:300]}")

    print("--------------------------------")
    print("Post diperiksa:", len(posts))
    print("Metrik berjaya disimpan:", collected)
    print("Metrik tak tersedia / gagal:", unavailable)
    collect_account_history(api)
    print("Nota: perlukan permission threads_manage_insights.")
    print("--------------------------------")


if __name__ == "__main__":
    main()
