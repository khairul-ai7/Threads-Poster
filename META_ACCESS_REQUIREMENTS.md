# Meta Threads API access required for external discovery

Posting, own-post reply, own-post analytics and reading replies to the account's own posts use the official Threads Graph API.

Features that search for posts written by other Threads accounts require Meta permission `threads_keyword_search` at the access level Meta requires for the app. Recent GitHub Actions logs show successful keyword-search HTTP calls returning only posts from `@qalesyanawra`. That is not proof of external search access.

## Required Meta action

1. Open the correct app in Meta for Developers.
2. Open App Review / Permissions and Features.
3. Request Advanced Access for `threads_keyword_search` and complete any review requirements Meta shows.
4. After approval, reauthorize the Threads user so the token includes the approved permission.
5. Replace GitHub Actions Secret `THREADS_TOKEN` with the newly authorized token.
6. Run Learning and Public Commenter manually. Confirm logs show external creators before enabling their scheduled workflows.

## Enable scheduled workflows after verification

Set repository variable:

`THREADS_EXTERNAL_SEARCH_ENABLED=true`

The Learning and Public Commenter scheduled jobs are gated until this variable is exactly `true`. Manual dispatch remains available for testing. If the API still returns only the connected account, scripts exit with a failure status and record `external_access_missing`.

## Behaviour while access is pending

- No scraping or browser automation.
- The connected account's own posts are excluded from external learning and public commenting.
- A successful keyword-search HTTP response is not treated as proof of external access.
- Scheduled external-search jobs remain paused while the variable is unset.
- Independent features such as original Gemini post generation, own-post replies, own-post insights and the manual follow tracker continue.

Code cannot grant Meta access or bypass a permission decision.
