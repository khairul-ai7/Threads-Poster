# Threads AI Autopilot — Batch 1

This ZIP contains the first foundation batch only:

- `config.py`: environment settings and safe defaults.
- `memory.py`: local JSON memory, deduplication and activity log.
- `requirements.txt`: dependency declaration.

## Important

This is **not yet the complete Threads Autopilot**. It does not yet publish posts,
discover public posts, comment, reply, or run GitHub Actions.

Public-post discovery and commenting must be implemented only against Meta's
currently supported Threads API endpoints and permissions. Do not assume the
API permits every requested interaction.

## Safe defaults

- `DRY_RUN=true`
- `ENABLE_PUBLIC_COMMENTS=false`
- `ENABLE_OWN_REPLIES=false`

Keep API credentials in GitHub Secrets. Never put access tokens in source files.

## Local check

```bash
python -m py_compile config.py memory.py
```

The memory file is created under `data/memory.json` when the program first writes
to it. GitHub Actions runners are temporary, so a later workflow must explicitly
persist memory between runs (for example, by committing a state file with carefully
scoped permissions or using another durable storage mechanism).
