# Qalesya — repository map and maintenance guide

This repository is dedicated to **@qalesyanawra** (GitHub Actions, Meta Threads API and Gemini). Do not reuse its account credentials for other Threads accounts.

## File layout

| Location | Responsibility |
| --- | --- |
| `.github/workflows/` | Master dispatch, core jobs, external-access jobs, CI and Gemini diagnostics |
| `.github/scripts/` | Offline checks, repository audit, state persistence and key diagnostics |
| `post.py`, `smart_scheduler.py` | Content generation, scheduling, validation and publication |
| `reply.py`, `follow_for_follow.py`, `engage.py` | Own-post replies, follow-claim tracker and relevant public-post engagement |
| `ai_brain.py`, `company_ai.py`, `writing_style.py` | Gemini integration, AI roles and writing constraints |
| `learn.py`, `affiliate_learning.py`, `malaysia_topic_discovery.py` | Learning and external discovery |
| `threads_api.py`, `config.py`, `validate_setup.py` | Meta client, configuration and account verification |
| `performance.py`, `analytics.py`, `memory.py` | Insights, reports and learning history |
| `music_drafts.py` | Manual music-draft suggestions; no automatic audio upload |
| `state_io.py`, `supabase_sync.py` | Atomic JSON writes and dashboard synchronization |
| `products.csv` | Affiliate product catalog |
| Root JSON files | Persisted operational history and queues; do not delete merely to tidy the tree |
| `dashboard/` | Read-only dashboard frontend |
| `tests/` | Regression tests |
| `docs/`, `README.md`, `META_ACCESS_REQUIREMENTS.md` | System documentation |

## Workflow schedule

All cron triggers use GitHub Actions UTC; Malaysia is UTC+8. The listed intervals are intended schedules, not guaranteed execution times.

- Core posting: minutes 07 and 37, with a minimum 45-minute posting interval and smart scheduling.
- Own-post replies: minutes 07, 22, 37 and 52, up to two replies per execution. Detection is separate from reply limits.
- External public-comment checks: minutes 17 and 47; publishing is gated by Meta access and the explicit live-comment switch.
- External learning: minute 29 every four hours.
- Follow tracker: minute 23 every six hours; actual following remains manual.

Use Master Control for manual execution and the comment-only option when no new post is wanted. Do not enable external operations merely because a scheduled workflow ran.

## Maintenance checklist

1. Keep all credentials in GitHub Secrets, not source or state files.
2. Run `bash .github/scripts/check.sh` from the repository root before merging. It checks Python syntax, shell syntax, tracked JSON, the product CSV, local workflow entrypoints and regression tests.
3. Keep workflow entrypoints and state-file paths stable unless all readers, writers, tests and dashboard mappings are migrated together.
4. Review the dashboard configuration display whenever cron schedules or quotas change.
5. Preserve state and historical records. Review retention and public-dashboard visibility separately before removing records.
6. Verify live Meta permissions, actual post/reply IDs and workflow results separately from offline CI.

The audit is offline and does not certify third-party availability, every possible execution path, or actual account permissions.
