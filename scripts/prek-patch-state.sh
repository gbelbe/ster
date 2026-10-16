#!/usr/bin/env bash
# What each leftover prek stash patch would do to the working tree it is run from.
#
#   scripts/prek-patch-state.sh [DIR]      (default ~/.cache/prek/patches; run from the repo root)
#
# One line per patch: "already:<path>" when its changes are already in this tree (it applies in
# reverse, so replaying it would change nothing), "stale:<path>" when it is not (it would change this
# tree, or it belongs to another project). scripts/ci.sh refuses to start on the second kind only.
set -euo pipefail

dir="${1:-${HOME}/.cache/prek/patches}"
for patch in "$dir"/*.patch; do
  [[ -e "$patch" ]] || continue
  if git apply --check --reverse "$patch" >/dev/null 2>&1; then
    echo "already:$patch"
  else
    echo "stale:$patch"
  fi
done
