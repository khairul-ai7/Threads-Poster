
import os
import sys

required = [
    "THREADS_TOKEN",
    "THREADS_USER_ID",
    "GEMINI_API_KEY",
]

missing = [key for key in required if not os.getenv(key)]

print("Threads AI Autopilot Setup Check")
print("--------------------------------")

if missing:
    print("Missing GitHub Secrets:")
    for key in missing:
        print(f"- {key}")
    sys.exit(1)

print("All required secrets are configured.")
