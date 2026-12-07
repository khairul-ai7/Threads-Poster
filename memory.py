import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import RLock
from config import settings

_LOCK = RLock()
MY_TZ = timezone(timedelta(hours=8))

def now_iso():
    return datetime.now(MY_TZ).isoformat()

def empty_memory():
    return {
        "version": 1,
        "updated_at": now_iso(),
        "posts": [],
        "discovered_posts": [],
        "commented_posts": [],
        "replied_posts": [],
        "promoted_products": [],
        "topic_history": [],
        "activity": []
    }

class Memory:
    def __init__(self, path=None):
        self.path = Path(path or settings.state_file)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self):
        with _LOCK:
            if not self.path.exists():
                return empty_memory()
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    return empty_memory()
                base = empty_memory()
                for key in base:
                    if key in data:
                        base[key] = data[key]
                return base
            except (OSError, json.JSONDecodeError):
                print("Amaran: memory rosak, menggunakan memory kosong.")
                return empty_memory()

    def save(self, data):
        with _LOCK:
            data["updated_at"] = now_iso()
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            os.replace(temporary, self.path)

    def already_processed(self, post_id, category="discovered_posts"):
        data = self.load()
        return any(str(item.get("id")) == str(post_id)
                   for item in data.get(category, []))

    def record(self, category, post_id, extra=None):
        allowed = {"posts", "discovered_posts", "commented_posts",
                   "replied_posts", "promoted_products"}
        if category not in allowed:
            raise ValueError("Kategori memory tidak sah.")
        data = self.load()
        items = data.setdefault(category, [])
        post_id = str(post_id)
        if any(str(item.get("id")) == post_id for item in items):
            return False
        entry = {"id": post_id, "time": now_iso()}
        if isinstance(extra, dict):
            entry.update(extra)
        items.append(entry)
        data[category] = items[-2000:]
        self.save(data)
        return True

    def record_topic(self, topic):
        data = self.load()
        topics = data.setdefault("topic_history", [])
        topics.append({"topic": str(topic)[:200], "time": now_iso()})
        data["topic_history"] = topics[-500:]
        self.save(data)

    def log(self, action, status, details=None):
        data = self.load()
        activity = data.setdefault("activity", [])
        activity.append({
            "action": str(action),
            "status": str(status),
            "details": str(details or "")[:500],
            "time": now_iso()
        })
        data["activity"] = activity[-1000:]
        self.save(data)

    def recent_topics(self, limit=30):
        data = self.load()
        return [item.get("topic", "")
                for item in data.get("topic_history", [])[-limit:]]

memory = Memory()
