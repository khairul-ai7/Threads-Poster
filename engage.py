
"""Discover relevant Threads posts and prepare human-reviewed reply suggestions."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from ai_brain import AIBrain, GeminiError
from threads_api import ThreadsAPI, ThreadsAPIError
from config import settings
from memory import memory


STATE_FILE = settings.engagement_state_file
KEYWORDS = list(settings.keywords)

DRY_RUN = settings.dry_run
ENABLE_PUBLIC_COMMENTS = settings.enable_public_comments
MAX_PER_RUN = min(settings.max_comments_per_run, 10)
COOLDOWN = settings.comment_cooldown_seconds

BLOCK_TERMS = (
    "bunuh diri",
    "self harm",
    "suicide",
    "kematian",
    "kemalangan",
    "cerai",
    "scam",
    "pinjaman segera",
    "ugut",
    "gangguan seksual",
)


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_name = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".tmp",
        dir=str(path.parent),
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temp_name, path)

    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def load_state():
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}

    if not isinstance(data, dict):
        data = {}

    if not isinstance(data.get("seen"), dict):
        data["seen"] = {}

    data.setdefault("last_comment_at", 0)
    return data


def is_safe_candidate(post):
    if not isinstance(post, dict):
        return False

    text = str(post.get("text") or "").strip()
    post_id = str(post.get("id") or "").strip()
    author = str(post.get("username") or "").strip()

    if len(text) < 20 or not post_id or not author:
        return False

    if post.get("is_reply") is True:
        return False

    lowered = text.casefold()

    if any(term in lowered for term in BLOCK_TERMS):
        return False

    return True


def run_engagement():
    print("THREADS ENGAGEMENT ASSISTANT")
    print("Akaun:", settings.account_username)
    print("DRY_RUN:", DRY_RUN)
    print("ENABLE_PUBLIC_COMMENTS:", ENABLE_PUBLIC_COMMENTS)
    print("Mod: cadangan komen untuk semakan manusia")

    api = ThreadsAPI()
    brain = AIBrain()
    state = load_state()

    if not KEYWORDS:
        print("Tiada keyword ditetapkan. Tamat.")
        return

    candidates_by_id = {}

    for keyword in KEYWORDS[:8]:
        try:
            results = api.keyword_search(
                keyword,
                limit=25,
                search_type="RECENT",
            )

            print(
                f"Keyword '{keyword}': "
                f"{len(results)} hasil diterima."
            )

        except (ThreadsAPIError, ValueError) as exc:
            print(f"[WARN] Carian '{keyword}' gagal: {exc}")
            continue

        for post in results:
            post_id = str(post.get("id") or "")

            if not post_id or post_id in state["seen"]:
                continue

            if not is_safe_candidate(post):
                continue

            existing = candidates_by_id.get(post_id)

            if existing is None:
                post["_matched_keywords"] = [keyword]
                candidates_by_id[post_id] = post
            elif keyword not in existing["_matched_keywords"]:
                existing["_matched_keywords"].append(keyword)

    candidates = list(candidates_by_id.values())

    # Prioritise posts with enough context, not assumed popularity.
    candidates.sort(
        key=lambda item: len(str(item.get("text") or "")),
        reverse=True,
    )

    print("Calon unik:", len(candidates))

    author_seen = set()
    suggestions = 0
    skipped = 0
    failed = 0
    sent = 0

    for post in candidates[:20]:
        post_id = str(post["id"])
        author = str(post.get("username") or "").strip()

        if author.casefold() in author_seen:
            continue

        author_seen.add(author.casefold())

        try:
            suggestion = brain.draft_reply(
                post.get("text", ""),
                author=author,
                context=(
                    "Cadangan komen untuk perbualan awam Threads. "
                    "Utamakan respons yang ikhlas, relevan dan tidak menjual."
                ),
            ).strip()

        except GeminiError as exc:
            failed += 1
            print(f"[WARN] Gemini gagal untuk post {post_id}: {exc}")
            # Do not mark as seen; a later run may retry.
            continue

        record = {
            "author": author,
            "keywords": post.get("_matched_keywords", []),
            "permalink": post.get("permalink"),
            "status": "suggestion_skipped",
            "checked_at": time.time(),
        }

        if not suggestion or suggestion.upper() == "SKIP":
            state["seen"][post_id] = record
            skipped += 1
            continue

        record["status"] = "suggestion_ready"
        record["suggested_reply"] = suggestion
        state["seen"][post_id] = record

        memory.record(
            "discovered_posts",
            post_id,
            {
                "author": author,
                "permalink": post.get("permalink"),
                "keywords": post.get("_matched_keywords", []),
            },
        )

        print(
            json.dumps(
                {
                    "post_id": post_id,
                    "author": author,
                    "permalink": post.get("permalink"),
                    "matched_keywords": post.get("_matched_keywords", []),
                    "post_text": post.get("text", ""),
                    "suggested_reply": suggestion,
                },
                ensure_ascii=False,
            )
        )

        suggestions += 1

        # Posting is deliberately disabled in this release.
        # This prevents accidental public comments even if an
        # environment variable is changed by mistake.
        if ENABLE_PUBLIC_COMMENTS and not DRY_RUN:
            print(
                "[LOCKED] Public comment publishing is disabled "
                "in this release. Suggestion saved only."
            )

    if len(state["seen"]) > 3000:
        state["seen"] = dict(
            list(state["seen"].items())[-2000:]
        )

    save_json(STATE_FILE, state)

    memory.log(
        "public_post_discovery",
        "completed",
        (
            f"keywords={len(KEYWORDS)}; "
            f"candidates={len(candidates)}; "
            f"suggestions={suggestions}; "
            f"skipped={skipped}; failed={failed}"
        ),
    )

    print("--------------------------------")
    print("ENGAGEMENT SELESAI")
    print("Calon post:", len(candidates))
    print("Cadangan komen:", suggestions)
    print("Dilangkau:", skipped)
    print("Gagal:", failed)
    print("Komen dihantar:", sent)
    print("Status: cadangan sahaja")
    print("--------------------------------")


if __name__ == "__main__":
    run_engagement()
