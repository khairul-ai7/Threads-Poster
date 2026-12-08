"""Run a worker, forward sanitized logs, and publish a safe dashboard snapshot."""
from __future__ import annotations
import json, os, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

URL = os.getenv("SUPABASE_URL", "").rstrip("/")
KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
RUN_ID = os.getenv("GITHUB_RUN_ID", "local")
STAGE = os.getenv("LIVE_STAGE", "worker")
ROOT = Path(__file__).resolve().parent
SECRET_PATTERNS = [
    (re.compile(
        r"(?i)\b(THREADS_TOKEN|THREADS_USER_ID|GEMINI_API_KEY|"
        r"SUPABASE_SERVICE_ROLE_KEY|SUPABASE_PUBLISHABLE_KEY|"
        r"access_token|api[_-]?key|authorization)\b\s*[:=]\s*"
        r"(?:Bearer\s+)?['\"]?([^\s,;'\"]+)"
    ), r"\1=[REDACTED]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [REDACTED]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,})\b"), "[REDACTED_KEY]"),
]
def safe_message(line: str) -> str:
    value = line.rstrip()[:1200]
    for pattern, replacement in SECRET_PATTERNS:
        value = pattern.sub(replacement, value)
    return value

def request_json(path: str, payload: dict, method: str = "POST", prefer: str = "return=minimal") -> bool:
    global _SUPABASE_WARNING_SHOWN
    if not URL or not KEY:
        if not _SUPABASE_WARNING_SHOWN:
            print(
                "[LIVE-DASHBOARD] Supabase disabled: set SUPABASE_URL and "
                "SUPABASE_SERVICE_ROLE_KEY in GitHub Actions Secrets.",
                file=sys.stderr,
            )
            _SUPABASE_WARNING_SHOWN = True
        return False

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(URL + path, data=body, headers={
        "apikey": KEY, "Authorization": "Bearer " + KEY,
        "Content-Type": "application/json", "Prefer": prefer,
    }, method=method)
    try:
        with urlopen(request, timeout=12):
            return True
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        if not _SUPABASE_WARNING_SHOWN:
            print(
                "[LIVE-DASHBOARD] Supabase delivery failed:",
                type(exc).__name__,
                file=sys.stderr,
            )
            _SUPABASE_WARNING_SHOWN = True
        return False


_SUPABASE_WARNING_SHOWN = False

def send_event(message: str, level: str = "info") -> None:
    request_json("/rest/v1/live_events", {
        "run_id": str(RUN_ID), "stage": STAGE, "level": level,
        "message": safe_message(message), "source": "github-actions",
    })

def read_json(name: str, fallback):
    try:
        with (ROOT / name).open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return fallback

def publish_snapshot() -> None:
    # Only operational state is sent. Credentials and environment variables are never included.
    names = {
        "post_state": ("post_state.json", {}),
        "engagement_state": ("engagement_state.json", {}),
        "own_reply_state": ("own_reply_state.json", {}),
        "own_reply_suggestions": ("own_reply_suggestions.json", {}),
        "external_conversation_state": ("conversation_reply_state.json", {}),
        "external_conversation_suggestions": ("conversation_reply_suggestions.json", {}),
        "analytics_history": ("analytics_history.json", []),
        "memory": ("memory.json", {}),
        "learning_state": ("learning_state.json", {}),
        "affiliate_learning_state": ("affiliate_learning_state.json", {}),
        "learning_budget": ("learning_budget.json", {}),
        "gemini_budget": ("gemini_budget.json", {}),
    }
    data = {key: read_json(filename, fallback) for key, (filename, fallback) in names.items()}
    request_json("/rest/v1/live_snapshots?on_conflict=id", {
        "id": 1, "updated_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }, method="POST", prefer="resolution=merge-duplicates,return=minimal")

def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python live_runner.py script.py [args...]")
        return 2
    script = sys.argv[1]
    send_event("Worker started: " + script)
    print("[LIVE-DASHBOARD] Starting", script, flush=True)
    process = subprocess.Popen([sys.executable, "-u", script, *sys.argv[2:]],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        bufsize=1, encoding="utf-8", errors="replace")
    assert process.stdout is not None
    for raw in process.stdout:
        line = raw.rstrip("\r\n")
        print(line, flush=True)
        lowered = line.lower()
        level = "error" if any(word in lowered for word in ("traceback", "[error]", "::error::", "fatal")) else "info"
        if line.strip():
            send_event(line, level)
    code = process.wait()
    send_event(f"Worker finished: {script} (exit {code})", "error" if code else "success")
    publish_snapshot()
    return code

if __name__ == "__main__":
    raise SystemExit(main())
