#!/usr/bin/env bash
# The confidentiality walks and the two proof tests on an interpreter that ships SQLite 3.54
# (CPython 3.12.16), in a venv of its own outside the repository (P2-TOOLS-CF1).
#
# Usage: dev/sqlite354.sh [extra pytest arguments]
# Environment: TL_SQLITE354_ENV the venv directory (default ${XDG_CACHE_HOME:-$HOME/.cache}/tl-sqlite354-<hash of this checkout's path>, created on first use).
# Needs a uv that knows CPython 3.12.16 (uv >= 0.13); the venv is yours to delete afterwards.
set -eu

cd "$(dirname "${BASH_SOURCE[0]}")/.."
here="$(pwd -P)"
env_dir="${TL_SQLITE354_ENV:-${XDG_CACHE_HOME:-$HOME/.cache}/tl-sqlite354-$(printf %s "$here" | sha256sum | cut -c1-12)}"
UV_PROJECT_ENVIRONMENT="$env_dir" uv sync --frozen --all-packages --python 3.12.16 --quiet
py="$env_dir/bin/python"
"$py" - <<'PY'
import sqlite3
import sys

if sqlite3.sqlite_version_info < (3, 54):
    sys.exit(f"sqlite354: this interpreter ships SQLite {sqlite3.sqlite_version}, not 3.54")
print(f"sqlite354: SQLite {sqlite3.sqlite_version}")
PY
exec "$py" -m pytest -q -p no:cacheprovider \
  tests/confidentiality \
  packages/tl-core/tests/test_hidden_sql_nesting.py \
  packages/tl-api/tests/test_confidentiality_walk.py \
  packages/tl-mcp/tests/test_confidentiality_walk.py \
  packages/tl-web/tests/test_web_TW1.py \
  packages/tl-api/tests/test_api_insp.py \
  "$@"
