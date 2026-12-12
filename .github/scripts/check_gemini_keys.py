import json
import os
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_MODEL = "gemini-3.5-flash-lite"
checks = [
    ("GEMINI_API_KEY", "GEMINI_API_KEY", DEFAULT_MODEL),
    ("GEMINI_API_KEY_CEO", "GEMINI_API_KEY_CEO", os.getenv("GEMINI_MODEL_CEO") or DEFAULT_MODEL),
    (
        "GEMINI_API_KEY_MANAGER",
        "GEMINI_API_KEY_MANAGER",
        os.getenv("GEMINI_MODEL_MANAGER") or DEFAULT_MODEL,
    ),
    (
        "GEMINI_API_KEY_CONTENT",
        "GEMINI_API_KEY_CONTENT",
        os.getenv("GEMINI_MODEL_CONTENT") or DEFAULT_MODEL,
    ),
    (
        "GEMINI_API_KEY_GROWTH",
        "GEMINI_API_KEY_GROWTH",
        os.getenv("GEMINI_MODEL_GROWTH") or DEFAULT_MODEL,
    ),
]

results = []
for label, variable, model in checks:
    key = (os.getenv(variable) or "").strip()
    if not key:
        results.append((label, "NOT SET", model))
        print(f"{label}: NOT SET (will use shared-key fallback where applicable)")
        continue

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + urllib.parse.quote(model, safe="")
        + ":generateContent"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": "Reply with OK only."}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 8},
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.loads(response.read().decode("utf-8"))
        candidates = data.get("candidates") or []
        status = "PASS" if candidates else "AUTH OK; NO CANDIDATE"
    except urllib.error.HTTPError as exc:
        code = exc.code
        if code == 401:
            status = "INVALID KEY / UNSUPPORTED KEY TYPE (HTTP 401)"
        elif code == 403:
            status = "PERMISSION DENIED OR API NOT ENABLED (HTTP 403)"
        elif code == 404:
            status = "MODEL NOT FOUND; KEY STATUS NOT CONCLUSIVE (HTTP 404)"
        elif code == 429:
            status = "KEY ACCEPTED; QUOTA OR RATE LIMIT (HTTP 429)"
        else:
            status = f"HTTP {code}; REVIEW REQUIRED"
    except Exception as exc:
        # Report only exception type; never print request headers or secrets.
        status = f"NETWORK/TEST ERROR ({type(exc).__name__})"

    results.append((label, status, model))
    print(f"{label}: {status} | model={model}")

summary = [
    "## Gemini API key diagnostics",
    "",
    "| Secret | Result | Model |",
    "|---|---|---|",
]
summary.extend(f"| {name} | {status} | {model} |" for name, status, model in results)
summary += [
    "",
    "This checks API authentication and a minimal generation request only. Secret values are never printed.",
    "A workflow success means the diagnostic completed; inspect the table above for each key's result.",
]
with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
    handle.write("\n".join(summary) + "\n")
