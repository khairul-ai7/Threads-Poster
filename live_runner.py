"""Run an existing worker while forwarding sanitized live log events to Supabase."""
from __future__ import annotations
import json, os, re, subprocess, sys
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

URL = os.getenv("SUPABASE_URL", "").rstrip("/")
KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
RUN_ID = os.getenv("GITHUB_RUN_ID", "local")
STAGE = os.getenv("LIVE_STAGE", "worker")

SECRET_PATTERNS = [
    (re.compile(r"(?i)(access_token|api[_-]?key|authorization|bearer)\s*[:=]\s*[^\s,;]+"), r"\1=[REDACTED]"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,})\b"), "[REDACTED_KEY]"),
]

def safe_message(line: str) -> str:
    value = line.rstrip()[:1200]
    for pattern, replacement in SECRET_PATTERNS:
        value = pattern.sub(replacement, value)
    return value

def send_event(message: str, level: str = "info") -> None:
    if not URL or not KEY:
        return
    payload = json.dumps({
        "run_id": str(RUN_ID),
        "stage": STAGE,
        "level": level,
        "message": safe_message(message),
        "source": "github-actions",
    }).encode()
    request = Request(
        URL + "/rest/v1/live_events",
        data=payload,
        headers={
            "apikey": KEY,
            "Authorization": "Bearer " + KEY,
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=8):
            pass
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        print("[LIVE-DASHBOARD] Event delivery unavailable:", type(exc).__name__, file=sys.stderr)

def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python live_runner.py script.py [args...]")
        return 2
    script = sys.argv[1]
    args = [sys.executable, "-u", script, *sys.argv[2:]]
    send_event("Worker started: " + script)
    print("[LIVE-DASHBOARD] Starting", script, flush=True)
    process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, encoding="utf-8", errors="replace")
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
    return code

if __name__ == "__main__":
    raise SystemExit(main())
