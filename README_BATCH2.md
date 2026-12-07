# Threads AI Autopilot — Batch 2

Batch 2 adds:
- `threads_api.py`: official Meta Threads API client for keyword search, own posts, replies and publishing a reply.
- `ai_brain.py`: Gemini post/reply drafting.
- `engage.py`: keyword discovery and AI comment suggestions for public posts.
- `reply.py`: reads replies on your own posts and prepares suggested responses.
- `analytics.py`: local JSON summary.

## Install / merge
Copy these files into the same repository folder as Batch 1 (`config.py`, `memory.py`) and your existing `post.py`.
Do not delete your existing files. Add the new scripts and workflows separately.

## GitHub Actions secrets
Keep these in GitHub repository Settings → Secrets and variables → Actions:
- `THREADS_TOKEN`
- `THREADS_USER_ID`
- `GEMINI_API_KEY`

Optional repository variables:
- `THREADS_KEYWORDS` e.g. `Malaysia,kerja,gajet,affiliate`
- `GEMINI_MODEL` default `gemini-3.1-flash-lite`

## Safe first run
The code defaults to:
- `DRY_RUN=true`
- `ENABLE_PUBLIC_COMMENTS=false`
- `ENABLE_OWN_REPLIES=false`

This means it searches and prints suggested replies, but does not publish comments. Review logs first.

## Important Meta permission notes
Public keyword search requires `threads_keyword_search` advanced access to search public posts. Without it, results may be limited to your own posts. Reading replies on your own posts and publishing replies require the relevant Threads permissions/scopes. Meta may reject calls if your app token does not include them. Do not switch the safety flags on until the exact permissions are granted and a manual test succeeds.

The official Threads API supports keyword search and reply management subject to permissions. The search result is not a guarantee that every public post is replyable. This project deliberately uses the official Graph API and does not scrape Threads pages or automate browser actions.

## Run locally
```bash
python engage.py
python reply.py
python analytics.py
```

## Integration caveat
Batch 2 is an add-on, not yet the final complete autopilot. It does not change your existing scheduler or `post.py` posting logic. Batch 3 should wire all modules into the GitHub Actions schedule, persist JSON state between runs (e.g. via git commit or workflow artifact), validate API permissions, and add tests/approval controls.
