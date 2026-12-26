#!/usr/bin/env bash
# Commit just the generated publication registry without touching renderer artifacts.
set -euo pipefail
file=${1:?state path required}
message=${2:?commit message required}
repo=$(git rev-parse --show-toplevel)
[[ -f "$repo/$file" ]] || exit 0
scratch=$(mktemp -d)
worktree="$scratch/checkout"
cleanup() { git worktree remove --force "$worktree" >/dev/null 2>&1 || true; rmdir "$scratch" 2>/dev/null || true; }
trap cleanup EXIT
git worktree add --quiet --detach "$worktree" HEAD
mkdir -p "$worktree/$(dirname "$file")"
cp "$repo/$file" "$worktree/$file"
git -C "$worktree" add -- "$file"
if git -C "$worktree" diff --cached --quiet; then exit 0; fi
git -C "$worktree" -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -m "$message"
# Other scheduled workflows can advance main during a long video render.
# Rebase and retry without touching the original dirty checkout or output media.
for attempt in 1 2 3; do
  git -C "$worktree" fetch origin main
  git -C "$worktree" -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' rebase FETCH_HEAD
  if git -C "$worktree" push origin HEAD:main; then exit 0; fi
  sleep "$attempt"
done
printf '%s\n' 'Could not save publishing state after three push attempts.' >&2
exit 1
