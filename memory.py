
"""Persistent JSON memory for Threads AI Autopilot."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import RLock

from config import settings


MY_TZ = timezone(timedelta(hours=8))
_LOCK = RLock()

MEMORY_VERSION = 2
MAX_POSTS = 2000
MAX_DISCOVERED = 3000
MAX_PRODUCTS = 1000
MAX_TOPICS = 1000
MAX_ACTIVITY = 1500
MAX_METRICS = 3000


def now_iso():
    return datetime.now(MY_TZ).isoformat(timespec="seconds")


def empty_memory():
    return {
        "version": MEMORY_VERSION,
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "posts": [],
        "discovered_posts": [],
        "commented_posts": [],
        "replied_posts": [],
        "promoted_products": [],
        "topic_history": [],
        "activity": [],
        "performance": [],
        "learning": {
            "successful_hooks": [],
            "topic_scores": {},
            "format_scores": {},
        },
    }


def _safe_list(value):
    return value if isinstance(value, list) else []


def _safe_dict(value):
    return value if isinstance(value, dict) else {}


class Memory:
    def __init__(self, path=None):
        self.path = Path(
            path or settings.memory_file
        )
        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    def load(self):
        """Load memory and repair missing or invalid sections."""
        with _LOCK:
            if not self.path.exists():
                return empty_memory()

            try:
                raw = self.path.read_text(
                    encoding="utf-8"
                )
                data = json.loads(raw)

                if not isinstance(data, dict):
                    raise ValueError("Memory root bukan objek JSON.")

            except (
                OSError,
                json.JSONDecodeError,
                ValueError
            ) as exc:
                print(
                    "[Memory] Amaran: fail memory tidak boleh dibaca: "
                    + str(exc)
                )
                return empty_memory()

            base = empty_memory()

            for key in (
                "created_at",
                "updated_at",
                "posts",
                "discovered_posts",
                "commented_posts",
                "replied_posts",
                "promoted_products",
                "topic_history",
                "activity",
                "performance",
            ):
                if key in data:
                    base[key] = data[key]

            base["version"] = MEMORY_VERSION

            for key in (
                "posts",
                "discovered_posts",
                "commented_posts",
                "replied_posts",
                "promoted_products",
                "topic_history",
                "activity",
                "performance",
            ):
                base[key] = _safe_list(base[key])

            learning = _safe_dict(data.get("learning"))

            base["learning"] = {
                "successful_hooks": _safe_list(
                    learning.get("successful_hooks")
                )[-100:],
                "topic_scores": _safe_dict(
                    learning.get("topic_scores")
                ),
                "format_scores": _safe_dict(
                    learning.get("format_scores")
                ),
            }

            return base

    def save(self, data):
        """Atomically save memory to prevent partial JSON writes."""
        if not isinstance(data, dict):
            raise ValueError("Data memory mesti berbentuk dictionary.")

        with _LOCK:
            data["version"] = MEMORY_VERSION
            data.setdefault("created_at", now_iso())
            data["updated_at"] = now_iso()

            self.path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            fd, temp_name = tempfile.mkstemp(
                prefix=self.path.name + ".",
                suffix=".tmp",
                dir=str(self.path.parent)
            )

            try:
                with os.fdopen(
                    fd,
                    "w",
                    encoding="utf-8"
                ) as file:
                    json.dump(
                        data,
                        file,
                        ensure_ascii=False,
                        indent=2
                    )
                    file.write("\n")
                    file.flush()
                    os.fsync(file.fileno())

                os.replace(
                    temp_name,
                    self.path
                )

            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise

    @staticmethod
    def _contains(items, item_id):
        target = str(item_id)

        for item in items:
            if not isinstance(item, dict):
                continue

            if str(item.get("id", "")) == target:
                return True

        return False

    def already_processed(
        self,
        post_id,
        category="discovered_posts"
    ):
        data = self.load()
        items = data.get(category, [])

        if not isinstance(items, list):
            return False

        return self._contains(items, post_id)

    def record(
        self,
        category,
        post_id,
        extra=None
    ):
        """Record an ID once; return False for duplicates."""
        allowed = {
            "posts",
            "discovered_posts",
            "commented_posts",
            "replied_posts",
            "promoted_products",
        }

        if category not in allowed:
            raise ValueError(
                f"Kategori memory tidak dibenarkan: {category}"
            )

        if post_id is None or str(post_id).strip() == "":
            raise ValueError("ID rekod kosong.")

        data = self.load()
        items = data.setdefault(category, [])

        if self._contains(items, post_id):
            return False

        entry = {
            "id": str(post_id),
            "time": now_iso(),
        }

        if isinstance(extra, dict):
            # Keep metadata bounded and JSON serialisable.
            for key, value in extra.items():
                if key in {"id", "time"}:
                    continue

                try:
                    json.dumps(value, ensure_ascii=False)
                    entry[str(key)[:80]] = value
                except (TypeError, ValueError):
                    entry[str(key)[:80]] = str(value)[:500]

        items.append(entry)

        limits = {
            "posts": MAX_POSTS,
            "discovered_posts": MAX_DISCOVERED,
            "commented_posts": MAX_DISCOVERED,
            "replied_posts": MAX_DISCOVERED,
            "promoted_products": MAX_PRODUCTS,
        }

        data[category] = items[-limits[category]:]
        self.save(data)
        return True

    def record_topic(self, topic, category="general"):
        topic = str(topic or "").strip()

        if not topic:
            return False

        data = self.load()
        topics = data.setdefault("topic_history", [])

        topics.append({
            "topic": topic[:200],
            "category": str(category)[:50],
            "time": now_iso(),
        })

        data["topic_history"] = topics[-MAX_TOPICS:]
        self.save(data)
        return True

    def recent_topics(self, limit=30, category=None):
        data = self.load()
        topics = data.get("topic_history", [])

        if category:
            topics = [
                item for item in topics
                if item.get("category") == category
            ]

        limit = max(0, min(int(limit), MAX_TOPICS))

        return [
            item.get("topic", "")
            for item in topics[-limit:]
            if isinstance(item, dict)
        ]

    def log(
        self,
        action,
        status,
        details=None
    ):
        data = self.load()
        activity = data.setdefault("activity", [])

        activity.append({
            "action": str(action)[:100],
            "status": str(status)[:50],
            "details": str(details or "")[:500],
            "time": now_iso(),
        })

        data["activity"] = activity[-MAX_ACTIVITY:]
        self.save(data)

    def record_performance(
        self,
        post_id,
        metrics,
        category="unknown",
        hook="",
        topic="",
        created_at=""
    ):
        """Store actual metrics returned for an owned post."""
        if not post_id or not isinstance(metrics, dict):
            return False

        clean_metrics = {}

        for key in (
            "views",
            "likes",
            "replies",
            "reposts",
            "quotes",
            "shares",
        ):
            value = metrics.get(key)

            if (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and value >= 0
            ):
                clean_metrics[key] = value

        if not clean_metrics:
            return False

        data = self.load()
        history = data.setdefault("performance", [])

        # Update an existing record rather than duplicating it.
        existing = None

        for item in history:
            if str(item.get("id")) == str(post_id):
                existing = item
                break

        previous_metrics = (
            existing.get("metrics", {})
            if isinstance(existing, dict) and isinstance(existing.get("metrics"), dict)
            else {}
        )
        merged_metrics = dict(previous_metrics)
        merged_metrics.update(clean_metrics)

        views = merged_metrics.get("views", 0)
        weighted_engagements = (
            merged_metrics.get("likes", 0)
            + 2 * merged_metrics.get("replies", 0)
            + 2 * merged_metrics.get("reposts", 0)
            + 2 * merged_metrics.get("quotes", 0)
            + merged_metrics.get("shares", 0)
        )
        engagement_rate = (
            weighted_engagements / views
            if isinstance(views, (int, float)) and views > 0
            else None
        )
        record = {
            "id": str(post_id),
            "category": str(category)[:40],
            "hook": str(hook)[:200],
            "topic": str(topic)[:160],
            "created_at": str(created_at)[:80],
            "metrics": merged_metrics,
            "weighted_engagements": weighted_engagements,
            "engagement_rate": engagement_rate,
            "updated_at": now_iso(),
        }

        if existing is None:
            history.append(record)
        else:
            existing.update(record)

        data["performance"] = history[-MAX_METRICS:]
        self.save(data)
        return True

    def record_successful_hook(
        self,
        hook,
        score=None,
        category="unknown"
    ):
        hook = str(hook or "").strip()

        if not hook:
            return False

        data = self.load()
        learning = data.setdefault("learning", {})
        hooks = learning.setdefault("successful_hooks", [])

        hooks.append({
            "hook": hook[:200],
            "score": score,
            "category": str(category)[:40],
            "time": now_iso(),
        })

        learning["successful_hooks"] = hooks[-100:]
        self.save(data)
        return True

    def successful_hooks(self, limit=10):
        data = self.load()
        learning = data.get("learning", {})
        hooks = learning.get("successful_hooks", [])

        limit = max(0, min(int(limit), 100))

        return [
            item.get("hook", "")
            for item in hooks[-limit:]
            if isinstance(item, dict)
            and item.get("hook")
        ]

    def summary(self):
        data = self.load()

        return {
            "posts": len(data.get("posts", [])),
            "discovered_posts": len(
                data.get("discovered_posts", [])
            ),
            "commented_posts": len(
                data.get("commented_posts", [])
            ),
            "replied_posts": len(
                data.get("replied_posts", [])
            ),
            "promoted_products": len(
                data.get("promoted_products", [])
            ),
            "topics": len(data.get("topic_history", [])),
            "performance_records": len(
                data.get("performance", [])
            ),
            "successful_hooks": len(
                data.get("learning", {}).get(
                    "successful_hooks", []
                )
            ),
            "updated_at": data.get("updated_at"),
        }


memory = Memory()
