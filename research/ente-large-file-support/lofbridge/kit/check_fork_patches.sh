#!/usr/bin/env bash
# WP-Q3 oracle: do the cap patches apply to an Ente checkout, and do the server tests pass?
# Usage: kit/check_fork_patches.sh /path/to/ente-checkout [/path/to/patches]
# The checkout is never modified: the check runs in a throwaway local clone.
set -euo pipefail
FORK="${1:?usage: check_fork_patches.sh PATH_TO_ENTE_CHECKOUT [PATCH_DIR]}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCHES="${2:-$HERE/../../patches}"
fail=0
say() { printf '%s %s\n' "$1" "$2"; }

git -C "$FORK" rev-parse --git-dir >/dev/null 2>&1 || { say FAIL "$FORK is not a git checkout"; exit 2; }
if ! git -C "$FORK" diff --quiet || ! git -C "$FORK" diff --cached --quiet; then
  say FAIL "the checkout has uncommitted changes; commit or stash them first"; exit 2
fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
git clone --quiet --local "$FORK" "$TMP/ente"
git -C "$TMP/ente" checkout --quiet "$(git -C "$FORK" rev-parse HEAD)"

shopt -s nullglob
patches=("$PATCHES"/0*.patch)
[ "${#patches[@]}" -gt 0 ] || { say FAIL "no patches found in $PATCHES"; exit 2; }
for p in "${patches[@]}"; do
  if git -C "$TMP/ente" apply --check "$p" 2>/dev/null; then
    git -C "$TMP/ente" apply "$p"; say PASS "applies: $(basename "$p")"
  else
    say FAIL "does not apply: $(basename "$p")"; fail=1
  fi
done

if [ "$fail" -eq 0 ]; then
  if grep -q "194" "$TMP/ente/web/packages/gallery/services/upload/upload-service.ts"; then
    say PASS "web upload check carries the new cap"
  else say FAIL "web upload check still carries the old cap"; fail=1; fi
  if command -v go >/dev/null 2>&1; then
    if (cd "$TMP/ente/server" && go vet ./pkg/controller/ && go test ./pkg/controller/ -run 'FileSize|MaxFile' -count=1); then
      say PASS "go vet and the file-size tests pass"
    else say FAIL "go vet or the file-size tests fail"; fail=1; fi
  else
    say WARN "go is not installed; server tests were not run"
  fi
fi
[ "$fail" -eq 0 ] && say PASS "all checks passed" || say FAIL "some checks failed"
exit "$fail"
