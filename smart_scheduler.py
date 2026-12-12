"""Data-led posting window gate using verified own-account analytics only."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from posting_policy import AFFILIATE_START_HOUR, MY_TZ, affiliate_posting_allowed

ROOT = Path(__file__).resolve().parent
LEARNING_FILE = ROOT / "learning_state.json"
HISTORY_FILE = ROOT / "analytics_history.json"
MIN_POSTS_PER_WINDOW = 2
TOP_WINDOWS = 3


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def collect_posting_windows():
    """Use latest snapshot only; older daily snapshots may repeat the same posts."""
    learning = _read(LEARNING_FILE)
    sessions = learning.get("sessions", []) if isinstance(learning, dict) else []
    latest = sessions[-1] if isinstance(sessions, list) and sessions else None
    windows = latest.get("posting_windows", []) if isinstance(latest, dict) else []
    if not windows:
        history = _read(HISTORY_FILE)
        reports = history if isinstance(history, list) else []
        report = reports[-1] if reports and isinstance(reports[-1], dict) else {}
        lr = report.get("learning", {})
        windows = lr.get("recommended_posting_windows", []) if isinstance(lr, dict) else []
    ranked = []
    for row in windows if isinstance(windows, list) else []:
        if not isinstance(row, dict):
            continue
        try:
            hour = int(row["hour"])
            posts = int(row.get("posts", 0))
            rate = float(row["average_engagement_rate"])
            views = int(row.get("total_views", 0))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if 0 <= hour <= 23 and posts >= MIN_POSTS_PER_WINDOW and rate >= 0:
            ranked.append(
                {
                    "hour": hour,
                    "posts": posts,
                    "views": max(0, views),
                    "average_engagement_rate": rate,
                }
            )
    ranked.sort(key=lambda x: (x["average_engagement_rate"], x["posts"], x["views"]), reverse=True)
    return ranked


def schedule_decision(now=None, manual=False, *, affiliate=False):
    """Return a transparent allow/hold decision in Malaysia local time."""
    current = now or datetime.now(MY_TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=MY_TZ)
    current = current.astimezone(MY_TZ)
    if affiliate and not affiliate_posting_allowed(current):
        return {"allowed": False, "reason": "outside_affiliate_hours", "selected_hours": []}
    if manual:
        return {"allowed": True, "reason": "manual_run", "selected_hours": []}
    windows = collect_posting_windows()
    if affiliate:
        windows = [row for row in windows if row["hour"] >= AFFILIATE_START_HOUR]
    if len(windows) < TOP_WINDOWS:
        return {
            "allowed": True,
            "reason": "insufficient_verified_samples_use_existing_cadence",
            "selected_hours": [],
        }
    selected = windows[:TOP_WINDOWS]
    hours = [item["hour"] for item in selected]
    allowed = current.hour in hours
    return {
        "allowed": allowed,
        "reason": "inside_learned_window" if allowed else "outside_learned_windows",
        "selected_hours": hours,
        "sampled_windows": selected,
        "checked_at": current.isoformat(timespec="minutes"),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Inspect smart posting windows.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    print(json.dumps(schedule_decision(manual=args.dry_run), ensure_ascii=False, indent=2))
