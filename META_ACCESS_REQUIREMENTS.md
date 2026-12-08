# Meta Threads API access required by external discovery

The posting, own-post reply, analytics, and learning code use the official Threads Graph API.

The features that search for posts written by other Threads accounts require the Meta permission `threads_keyword_search` with the access level Meta requires for the app. Recent GitHub Actions logs show that the API is returning only posts from the connected account, so external discovery, external-comment suggestions, and public-comment publishing are currently blocked by Meta access—not by Python syntax or Gemini.

## Required action in Meta

1. Open the correct app in Meta for Developers.
2. Open App Review / Permissions and Features.
3. Request Advanced Access for `threads_keyword_search` and complete any review requirements shown by Meta.
4. After Meta approves the permission, reauthorize the Threads user so the token includes the newly approved permission.
5. Replace the GitHub Actions secret `THREADS_TOKEN` with the newly authorized token. Do not put the token in repository files, issues, screenshots, or chat.
6. Run the Threads AI Learning and Threads AI Public Commenter workflows manually. Confirm their logs contain external creators, not only the connected account.

Do not treat a successful keyword-search HTTP response as proof that external access is enabled. The workflows verify whether results include other authors and record `external_access_missing` when the API returns only the connected account.

## What the code does while access is pending

- It does not scrape Threads, use browser automation, or attempt to bypass Meta permissions.
- It excludes the connected account's own posts from external learning and public commenting.
- It records the blocked status in the corresponding JSON state file and emits a GitHub Actions warning.
- Other independent functions continue where their required permissions are available.

A green workflow with this warning means the run completed safely, not that external discovery/commenting has been enabled.