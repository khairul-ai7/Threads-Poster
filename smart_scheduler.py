"""Data-driven posting window selection using verified own-account analytics.

Cold-start behaviour is permissive: when there is not enough evidence, posting
continues under the existing cooldown while analytics gathers a useful sample.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
LEARNING_FILE = ROOT / "learning_state.json"
TZ = ZoneInfo("Asia/Kuala_Lumpur")
TOP_WINDOWS = 12


def evaluate_post_window(category: str, now: datetime | None = None,
                         learning_file: str | Path = LEARNING_FILE) -> dict:
    """Return whether a category may publish now, based on measured local hours."""
    category = str(category or "").strip().lower()
    if category not in {"affiliate", "community"}:
        raise ValueError("Kategori posting tidak sah.")

    current = now or datetime.now(TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=TZ)
    current = current.astimezone(TZ)

    try:
        payload = json.loads(Path(learning_file).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        payload = {}

    sessions = payload.get("sessions", []) if isinstance(payload, dict) else []
    latest = next((item for item in reversed(sessions)
                   if isinstance(item, dict)
                   and item.get("source") == "own_threads_insights"
                   and isinstance(item.get("posting_windows_by_category"), dict)), None)
    if not latest:
        return {
            "allowed": True,
            "mode": "cold_start",
            "reason": "Belum ada data waktu mengikut kategori; mod pembelajaran dibenarkan.",
            "selected_hours": [],
        }

    windows = latest["posting_windows_by_category"].get(category, [])
    if not isinstance(windows, list):
        windows = []

    qualified = []
    for item in windows:
        if not isinstance(item, dict):
            continue
        hour = item.get("hour")
        try:
            posts = int(item.get("posts", 0) or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if isinstance(hour, int) and 0 <= hour <= 23 and posts >= 2:
            qualified.append(item)
    selected = qualified[:TOP_WINDOWS]
    if not selected:
        return {
            "allowed": True,
            "mode": "exploration",
            "reason": f"Belum cukup sampel untuk {category}; teruskan pengumpulan data tanpa dakwaan waktu terbaik.",
            "selected_hours": [],
        }

    hours = [item["hour"] for item in selected]
    allowed = current.hour in hours
    return {
        "allowed": allowed,
        "mode": "learned",
        "reason": (
            f"Waktu dipilih untuk {category}: "
            + ", ".join(f"{hour:02d}:00 MYT" for hour in hours)
            + (f". Sekarang {current:%H:%M} MYT; boleh post." if allowed
               else f". Sekarang {current:%H:%M} MYT; tunggu waktu pilihan.")
        ),
        "selected_hours": hours,
    }
