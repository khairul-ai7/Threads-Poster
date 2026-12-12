"""Sync workflow-owned JSON state into the existing Supabase dashboard snapshot."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_URL = "https://clrsvlhuaduwelcpsxak.supabase.co"
SNAPSHOT_ID = 1
STATE_KEYS = {
    "account_insights.json": "account_insights",
    "music_drafts.json": "music_drafts",
    "memory.json": "memory",
    "post_state.json": "post_state",
    "learning_state.json": "learning_state",
    "malaysia_topics_state.json": "malaysia_topics_state",
    "learning_budget.json": "learning_budget",
    "own_reply_state.json": "own_reply_state",
    "own_reply_suggestions.json": "own_reply_suggestions",
    "engagement_state.json": "engagement_state",
    "analytics_history.json": "analytics_history",
    "affiliate_learning_state.json": "affiliate_learning_state",
    "follow_for_follow_state.json": "follow_for_follow_state",
    "company_state.json": "company_state",
}


def load_state_files(paths):
    updates = {}
    for raw_path in paths:
        path = Path(raw_path)
        key = STATE_KEYS.get(path.name)
        if not key or not path.is_file():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Gagal membaca state {path.name}: {exc}") from exc
        if not isinstance(value, (dict, list)):
            raise RuntimeError(f"Format state {path.name} tidak sah.")
        updates[key] = value
    return updates


def merge_snapshot_data(existing, updates, synced_at=None):
    data = dict(existing) if isinstance(existing, dict) else {}
    data.update(updates)
    data["automation_sync"] = {
        "synced_at": synced_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "state_keys_updated": sorted(updates),
        "source": "github-actions",
    }
    return data


def sync_snapshot(url, service_key, updates):
    patch = merge_snapshot_data({}, updates)
    body = json.dumps({"p_id": SNAPSHOT_ID, "p_patch": patch}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url.rstrip("/") + "/rest/v1/rpc/merge_live_snapshot_data",
        data=body,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "apikey": service_key,
            "Authorization": "Bearer " + service_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read().decode("utf-8").strip()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:700]
        raise RuntimeError(f"Supabase HTTP {exc.code}: {detail}") from None
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        raise RuntimeError(f"Supabase connection failed: {exc}") from None
    if raw.casefold() not in {"true", '"true"'}:
        raise RuntimeError("Supabase tidak mengesahkan kemas kini snapshot: " + raw[:300])


def normalize_supabase_url(value):
    """Accept a project root URL with or without one trailing slash."""
    raw = str(value or "").strip()
    if not raw:
        raise RuntimeError(
            "SUPABASE_URL kosong; gunakan URL projek https://<project-ref>.supabase.co."
        )
    candidate = raw.rstrip("/")
    parsed = urlsplit(candidate)
    hostname = (parsed.hostname or "").lower()
    valid_host = hostname.endswith(".supabase.co") and hostname != "supabase.co"
    if (
        parsed.scheme != "https"
        or not valid_host
        or parsed.username
        or parsed.password
        or parsed.port
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "SUPABASE_URL tidak sah. Tetapkan URL root projek penuh "
            "seperti https://<project-ref>.supabase.co (tanpa path dashboard)."
        )
    return f"https://{parsed.netloc}"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    url = normalize_supabase_url(os.getenv("SUPABASE_URL") or DEFAULT_URL)
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not service_key:
        print(
            "[SUPABASE] Sync dilangkau: GitHub Secret SUPABASE_SERVICE_ROLE_KEY belum ditetapkan."
        )
        return 0
    updates = load_state_files(argv)
    if not updates:
        print("[SUPABASE] Tiada fail state yang berubah untuk disegerakkan.")
        return 0
    sync_snapshot(url, service_key, updates)
    print("[SUPABASE] live_snapshots berjaya dikemas kini:", ", ".join(sorted(updates)))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("[SUPABASE ERROR]", str(exc)[:1000])
        raise SystemExit(1)
