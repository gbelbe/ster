#!/usr/bin/env bash
# What a quick run of the tests executes. Sourced by scripts/ci.sh.
#
#   pytest_targets   sets PYTEST_TARGETS to the test files the change can affect (import_footprint.py select),
#                    to tests/ when the selector says ALL or cannot answer, and to nothing when no test is
#                    affected. It never narrows without an answer: a failing selector runs every test.
#
# SELECT_CMD is the selector's command line; tests replace it.

SELECT_CMD="${SELECT_CMD:-uv run python scripts/import_footprint.py select --base origin/main}"

pytest_targets() {
  PYTEST_TARGETS=(tests/)
  local picked
  if ! picked=$($SELECT_CMD 2>/dev/null); then
    echo "the test selector failed: running every test" >&2
    return 0
  fi
  if [[ -z "$picked" ]]; then
    PYTEST_TARGETS=()
  elif [[ "$picked" != "ALL" ]]; then
    PYTEST_TARGETS=()
    while IFS= read -r path; do PYTEST_TARGETS+=("$path"); done <<< "$picked"
  fi
}
