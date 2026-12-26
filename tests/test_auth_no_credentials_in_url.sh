#!/bin/bash
# Regression: credentials must never be persisted in the git remote URL.
set -eo pipefail
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
export SYNC_DIR="$TMP/sync" GITHUB_TOKEN="dummy-token-for-test" GITHUB_USERNAME="tester" AUTH_METHOD="token"
mkdir -p "$SYNC_DIR/config" "$TMP/repo"
git -C "$TMP/repo" init -q
git -C "$TMP/repo" remote add origin "https://github.com/tester/repo.git"
source "$(dirname "$0")/../config/lib-common.sh"

setup_auth "$TMP/repo" "https://github.com/tester/repo.git"
url="$(git -C "$TMP/repo" remote get-url origin)"
[[ "$url" == "https://github.com/tester/repo.git" ]] || { echo "FAIL setup_auth url: $url"; exit 1; }
grep -q "dummy-token-for-test" "$TMP/repo/.git/config" && { echo "FAIL token persisted in .git/config"; exit 1; }

for bad in "https://tester:dummy-token-for-test@github.com/tester/repo.git" \
           "https://dummy-token-for-test@github.com/tester/repo.git"; do
  git -C "$TMP/repo" remote set-url origin "$bad"
  cleanup_auth "$TMP/repo"
  url="$(git -C "$TMP/repo" remote get-url origin)"
  [[ "$url" == "https://github.com/tester/repo.git" ]] || { echo "FAIL cleanup_auth: $url"; exit 1; }
done
echo "OK: no credentials in remote URL (both forms stripped, token not persisted)"
