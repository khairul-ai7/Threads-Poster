"""Small local analytics helper for GitHub Actions logs and JSON history."""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime, timezone

def summarise(posts_file="published_posts.json", engagement_file="engagement_state.json"):
    posts_path, engagement_path = Path(posts_file), Path(engagement_file)
    posts = json.loads(posts_path.read_text(encoding="utf-8")) if posts_path.exists() else []
    engagement = json.loads(engagement_path.read_text(encoding="utf-8")) if engagement_path.exists() else {"seen": {}}
    statuses = {}
    for item in engagement.get("seen", {}).values():
        status = item.get("status", "reviewed")
        statuses[status] = statuses.get(status, 0) + 1
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "published_posts_tracked": len(posts),
        "public_posts_reviewed": len(engagement.get("seen", {})),
        "engagement_status": statuses,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report

if __name__ == "__main__":
    summarise()
