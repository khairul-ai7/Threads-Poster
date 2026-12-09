#!/usr/bin/env bash
# Commit only the state files owned by the calling workflow, then safely
# synchronize with main before a normal push. Never force-push workflow state.
set -Eeuo pipefail

if [[ "$#" -eq 0 ]]; then
  echo "::error::No state files were supplied to save-state.sh."
  exit 2
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

for file in "$@"; do
  if [[ -f "$file" ]]; then
    git add -f -- "$file"
  else
    echo "::notice::State file not present in this run; skipped: $file"
  fi
done

if git diff --cached --quiet; then
  echo "No owned state changes to commit."
  exit 0
fi

commit_message="${STATE_COMMIT_MESSAGE:-Save workflow state [skip ci]}"
git commit -m "$commit_message"

# Some scripts create additional tracked or untracked runtime files. They are
# not part of the state commit; stash them so they cannot block the rebase.
if [[ -n "$(git status --porcelain --untracked-files=normal)" ]]; then
  echo "Stashing non-state worktree changes before syncing main."
  git stash push --include-untracked -m "workflow-state-save-${GITHUB_RUN_ID:-local}"
fi

pushed=false
for attempt in 1 2 3 4 5; do
  echo "Sync state commit with origin/main: attempt $attempt/5"
  git fetch origin main

  if ! git rebase origin/main; then
    echo "::error::State commit could not be rebased cleanly. No force-push was attempted."
    git rebase --abort || true
    exit 1
  fi

  if git push origin HEAD:main; then
    pushed=true
    break
  fi

  echo "main changed during push; retrying after a fresh fetch."
  if [[ "$attempt" -lt 5 ]]; then
    sleep "$((attempt * 2))"
  fi
done

if [[ "$pushed" != "true" ]]; then
  echo "::error::State commit was not pushed after five attempts."
  exit 1
fi

echo "WORKFLOW STATE SAVED SUCCESSFULLY"

if [[ -f "supabase_sync.py" ]]; then
  python supabase_sync.py "$@"
fi
