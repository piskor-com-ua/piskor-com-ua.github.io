#!/bin/sh
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"
configured=$(git config --get core.hooksPath || true)
if [ -n "$configured" ]; then
  printf '%s\n' "Existing core.hooksPath is $configured; merge the hooks manually instead of replacing it." >&2
  exit 1
fi
common=$(git rev-parse --path-format=absolute --git-common-dir)
hook="$common/hooks/pre-commit"
mkdir -p "$common/hooks"
if [ -e "$hook" ] && ! cmp -s .githooks/pre-commit "$hook"; then
  printf '%s\n' "Existing hook $hook differs; merge it manually instead of replacing it." >&2
  exit 1
fi
cp .githooks/pre-commit "$hook"
chmod +x "$hook"
printf '%s\n' 'Installed the shared pre-commit hook. Each linked worktree must stage scripts/precommit_check.py before committing.'
