# Threads AI Company — implementation notes

## Purpose
Build a four-worker AI company for the Threads account. The workers are:
1. CEO — sets strategy and makes the final decision.
2. Marketing Manager — chairs meetings and coordinates work.
3. Content Director — proposes short community posts and affiliate content.
4. Growth & Research Director — reviews measured performance, challenges ideas, and proposes experiments.

## Current foundation
- `company_ai.py` implements a bounded five-stage meeting:
  1. CEO strategy brief
  2. Manager agenda and assignments
  3. Content proposals
  4. Growth critique and scoring
  5. CEO final decision
- `company_state.json` is the shared local company memory. The existing state saver can sync it to Supabase when the configured service-role secret and RPC are available.
- Each AI meeting reads the latest verified report from `analytics_history.json`; missing metrics are explicitly marked unavailable, never invented.
- `python company_ai.py --dry-run` displays the organization without making API calls.
- `python company_ai.py --meeting` runs one planning meeting and uses the existing `GEMINI_API_KEY` for all four workers by default. Optional role-specific keys can override it.
- The company engine does not publish, comment, follow, delete, or change account settings. Existing Threads workflows remain the only publishing path.

## GitHub Secrets
- Required: existing `GEMINI_API_KEY` — shared by CEO, Marketing Manager, Content Director and Growth & Research Director.
- Optional overrides: `GEMINI_API_KEY_CEO`, `GEMINI_API_KEY_MANAGER`, `GEMINI_API_KEY_CONTENT`, `GEMINI_API_KEY_GROWTH`. Only add these if you intentionally want different credentials per worker.

Optional model overrides:
- `GEMINI_MODEL_CEO`
- `GEMINI_MODEL_MANAGER`
- `GEMINI_MODEL_CONTENT`
- `GEMINI_MODEL_GROWTH`

Do not commit API keys. A separate key does not guarantee a separate free quota. Quotas and billing are controlled by Google's project/account/model policies. The system must stop when a free quota is unavailable and must not silently switch to paid usage.

## Safety and operating rules
- Never invent views, likes, replies, reposts, clicks, orders, sales, or follower changes.
- Label ideas as hypotheses until supported by measured data.
- No current-affairs publishing.
- Use natural Malaysian everyday Malay, not formal Malay; light Northern slang and English only when natural.
- Keep replies short and relevant.
- Do not copy public creators' posts.
- Do not spam or use fake engagement.
- Respect Threads API permissions, rate limits, and platform policies.
- Human owner remains in control of live publishing, billing, credentials, and high-impact account changes.

## Not yet implemented
- Dashboard UI for the four workers and meeting history.
- Direct Supabase relational tables for meetings and worker scores (current state-file sync is the initial persistence path).
- Automated ingestion of audience-level analytics and verified affiliate conversions.
- Live execution approval pipeline from CEO decision to existing post scheduler.
- Automatic scaling of post volume. Daily targets are ceilings/targets, not guaranteed output.


## Owner-approved short-post learning (charter v3)
- Shared standard for all four AI workers: ordinary/community/Follower Threads posts are maximum 2 short lines and 140 characters total; aim for 90-120 characters when two lines are needed.
- Prefer one short line if it communicates the point. No long introductions, explanations, repeated calls to action, or extra paragraphs.
- Use natural everyday Malaysian wording. Example: "bekas transparent", not "bekas telus pandang".
- This is a permanent quality rule, not a one-off suggestion. The Follower Threads generator retries drafts that exceed the line/character limits or omit the DONE/manual-check instructions.
- Every published post also requires at least one relevant emoji (maximum two). A hard validator rejects drafts without one and requests a rewrite.
- The active charter and the latest three decisions/lessons are provided as bounded, read-only context to daily post generation and reply drafting. Existing company history is not rewritten or deleted.
- This style rule does not shorten substantive replies to comments beyond their existing separate reply limits.
