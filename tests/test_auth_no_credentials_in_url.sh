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

# The helper persisted in .git/config must be constant shell code. A hostile
# username is data, not code, and the helper must emit it only at runtime.
MALICIOUS_USERNAME='tester; printf INJECTED >&2; #'
if grep -Fq "$MALICIOUS_USERNAME" "$TMP/repo/.git/config"; then
  echo "FAIL username interpolated into persisted credential helper"
  exit 1
fi
credentials="$(printf 'protocol=https\\nhost=github.com\\n\\n' | \
  GITHUB_USERNAME="$MALICIOUS_USERNAME" GITHUB_TOKEN="dummy-token-for-test" \
  git -C "$TMP/repo" credential fill 2>"$TMP/helper.stderr")"
grep -Fqx "username=$MALICIOUS_USERNAME" <<<"$credentials" || {
  echo "FAIL credential helper did not return username as data"; exit 1;
}
grep -Fqx "password=dummy-token-for-test" <<<"$credentials" || {
  echo "FAIL credential helper did not return token from environment"; exit 1;
}
if grep -q "INJECTED" "$TMP/helper.stderr"; then
  echo "FAIL credential helper interpreted username as shell code"
  exit 1
fi

echo "OK: no credentials in remote URL; static env-backed helper; hostile username remains data"
