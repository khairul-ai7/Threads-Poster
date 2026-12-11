# Meta Threads API access required for external discovery

Posting, own-post replies, reading replies to the account's own posts and account-owned post insights are separate operations from keyword discovery. The core workflow stays independent from external keyword-search approval.

## Features isolated in Threads External Access Operations

1. Learning from public Threads posts (learn.py).
2. Learning from affiliate communities and creators (affiliate_learning.py).
3. Commenting on relevant public Threads posts (engage.py).

These operations require Meta Advanced Access for threads_keyword_search. Meta's standard access can allow a successful keyword-search request while returning only posts owned by the authenticated user; a successful HTTP response alone is not proof of public search access. See Meta's [Threads Keyword Search documentation](https://developers.facebook.com/docs/threads/keyword-search).

Public commenting also requires the app's normal Threads publishing permission to remain available. The account already uses publishing for its own posts and replies.

## Required Meta action

1. Open the correct app in Meta for Developers.
2. Open App Review / Permissions and Features.
3. Request Advanced Access for threads_keyword_search and complete the review requirements Meta shows.
4. After approval, reauthorize the Threads user so the access token includes the approved permission.
5. Replace GitHub Actions Secret THREADS_TOKEN with the newly authorized token.
6. Run the relevant operation manually in Threads External Access Operations. Confirm logs show posts from external creators before enabling scheduled operations.

## Enable scheduled external operations

Set repository variable:

```
THREADS_EXTERNAL_SEARCH_ENABLED=true
```

When the variable is not exactly true, the external workflow records a warning and skips search, learning and public comments without failing the core publishing workflow.

After activation:
- Public comments run every 30 minutes, limited to 3 per session and 100 per Malaysia-local day.
- General public-post learning and affiliate-community learning run every 4 hours.
- Manual dispatch remains available for individual operations.

If the variable is enabled but Meta still returns only the connected account, the relevant script reports external_access_missing or a search failure. Do not treat that run as successful external learning.

## Behaviour while access is pending

- No scraping or browser automation.
- The connected account's own posts are excluded from external learning and public commenting.
- A successful keyword-search HTTP response is not treated as proof of external access.
- External operations are isolated in their own workflow and do not block original Gemini posts, own-post replies, own-post insights or the manual follow tracker.
- Follow and follow-back remain manual; the official API integration does not automate following another user.

Code cannot grant Meta access or bypass a permission decision.

## Malaysia topic discovery

The legacy official Trending Topics endpoint was limited to US/JP in this integration and is not a Malaysia trend feed. That endpoint and its smoke test have been removed. Malaysia discovery now uses the official `keyword_search` operation with Malaysia-focused terms (Malaysia, Penang, Kuala Lumpur, Johor Bahru, local work/pay, food and shopping). This still requires Meta Advanced Access for `threads_keyword_search`; without it the external workflow must remain BLOCKED and must not claim to have learned from public Malaysian creators.
