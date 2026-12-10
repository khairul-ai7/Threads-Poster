"""Optional live smoke test for Meta Threads Trending Topics."""
import os
from threads_api import ThreadsAPI

app_id = os.getenv("THREADS_APP_ID", "").strip()
app_secret = os.getenv("THREADS_APP_SECRET", "").strip()
if not app_id or not app_secret:
    print("SKIPPED: add THREADS_APP_ID and THREADS_APP_SECRET GitHub Secrets.")
    raise SystemExit(0)

api = ThreadsAPI(token="not-used", user_id="0")
app_token = app_id + "|" + app_secret
for country in ("US", "JP"):
    topics = api.get_trending_topics(app_token, country)
    print(f"{country}: {len(topics)} trending topics received.")
    for topic in topics[:3]:
        print(" -", str(topic.get("title") or "(untitled)")[:120])
print("Trending Topics API smoke test completed.")
