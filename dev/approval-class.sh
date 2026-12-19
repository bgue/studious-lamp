#!/usr/bin/env bash
# Approval class of a diff (docs/build-spec/approval-matrix.md). Classifies the files changed on <branch>
# since its merge-base with <base> by path, and by a few added-line patterns, and says who may approve the
# merge: AUTO (the orchestrator, under the owner's delegation, and it logs the verdict) or OWNER (the owner
# only; the merge waits, dependents stack on the branch). Fails closed: a path no rule names is `unlisted`.
#
# Usage: dev/approval-class.sh <base> <branch>   (<base> is the branch being merged into)
# Output: one line per protected file `OWNER <class> <path>` (at most 20, then `+n more`), then the verdict
# `approval-class: AUTO|OWNER classes=<c1,c2,...> files=<n>`. Exit 0 AUTO, 1 OWNER, 2 usage.
# Protected classes: schema migration baseline words core-interface money access security allow-list
# dependency gates-and-rules unlisted test-weakening main-merge. Safe classes: docs tests dev src.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

usage() {
  echo "usage: dev/approval-class.sh <base> <branch>" >&2
  exit 2
}

[ $# -eq 2 ] || usage
case "$1" in -h | --help) usage ;; esac
base="$1"
branch="$2"
for ref in "$base" "$branch"; do
  if ! git rev-parse --verify -q "$ref^{commit}" >/dev/null; then
    echo "approval-class: unknown ref: $ref" >&2
    exit 2
  fi
done

# path_class <path>: prints the protected class of one path, or nothing (first match wins)
path_class() {
  local p="$1"
  case "$p" in
    # the rules and the gates themselves: a change here is never the orchestrator's to approve
    .claude/* | .github/* | AGENTS.md | CLAUDE.md | */AGENTS.md | justfile | dev/gate*.sh | dev/check-pins.sh | \
      dev/commit-check.sh | dev/approval-class.sh | dev/tests/test_approval_class.py | \
      docs/build-spec/approval-matrix.md | docs/build-spec/04-gates.md | docs/build-spec/KICKOFF.md | \
      docs/build-spec/process-v*.md) echo gates-and-rules; return ;;
    # baselines (a refresh blesses a break) and the derived pin manifest (it holds permission counts)
    docs/reference/openapi.baseline.json | packages/tl-schema/compat/* | tests/tools/*baseline* | \
      tests/pins/manifest.json) echo baseline; return ;;
    tests/pins/allow.txt | *allow-list* | *allowlist*) echo allow-list; return ;;
    pyproject.toml | */pyproject.toml | uv.lock | package.json | package-lock.json | requirements*.txt)
      echo dependency; return ;;
    docs/reference/access-words.md) echo words; return ;;
    docs/*) return ;; # the rest of docs is safe
    schema/* | packages/tl-schema/src/tl_schema/generated/*) echo schema; return ;;
    *migration* | *upcast* | *backfill*) echo migration; return ;;
    packages/tl-core/src/tl_core/links/vocabulary.py | packages/tl-tui/src/tl_tui/*_text.py | \
      packages/tl-web/src/tl_web/*words* | packages/tl-web/src/tl_web/*text*.py) echo words; return ;;
    packages/tl-core/src/tl_core/auth/* | *access_words* | *agent_scope* | *module_grants* | \
      packages/tl-modules/*/src/*/names.py | \
      packages/tl-api/src/tl_api/routes/auth.py | packages/tl-api/src/tl_api/routes/admin.py | \
      packages/tl-core/src/tl_core/feed/cards.py) echo access; return ;;
    *confidential* | *walk* | */test_hidden_sql_size.py | packages/tl-core/src/tl_core/viewer/bytes_token.py | \
      packages/tl-core/src/tl_core/integration/inbound/* | packages/tl-lake/src/tl_lake/guard.py | \
      packages/tl-mcp/src/tl_mcp/dev/guard.py | dev/tools/scan_secrets.py | *secret*) echo security; return ;;
    packages/tl-core/src/tl_core/modules.py | packages/tl-core/src/tl_core/intent.py | \
      packages/tl-core/src/tl_core/uow.py | packages/tl-core/src/tl_core/actions.py | \
      packages/tl-core/src/tl_core/ledger/* | packages/tl-core/src/tl_core/numbering/* | \
      packages/tl-core/src/tl_core/proposals/* | packages/tl-core/src/*contract*.py | packages/tl-adapters/* | \
      packages/tl-api/src/tl_api/openapi.py) echo core-interface; return ;;
    packages/tl-modules/cost/* | packages/*/src/*money* | packages/*/src/*currency* | packages/*/src/*price* | \
      packages/*/src/*invoice* | packages/*/src/*payment*) echo money; return ;;
  esac
}

# safe_class <path>: the class of a path no protected rule names; `unlisted` when no safe root holds it
safe_class() {
  case "$1" in
    dev/tests/* | tests/* | */tests/*) echo tests ;;
    docs/*) echo docs ;;
    dev/*) echo dev ;;
    packages/*) echo src ;;
    *) echo unlisted ;;
  esac
}

mapfile -t files < <(git diff --name-only --no-renames "$base"..."$branch")
declare -A removed=() # path -> removed lines ("-" for a binary file)
while IFS=$'\t' read -r _ del path; do removed[$path]="$del"; done < <(git diff --numstat --no-renames "$base"..."$branch")
declare -A seen=()
hits=()
for f in "${files[@]}"; do
  [ -n "$f" ] || continue
  protected="$(path_class "$f" | head -n 1)"
  # a walk or confidentiality TEST that only gains lines is a stronger test, not a weaker one
  if [ "$protected" = security ]; then
    case "$f" in
      dev/tests/* | tests/* | */tests/*)
        [ "${removed[$f]:-x}" != 0 ] || protected=""
        ;;
    esac
  fi
  if [ -n "$protected" ]; then
    seen[$protected]=1
    hits+=("OWNER $protected $f")
    continue
  fi
  c="$(safe_class "$f")"
  seen[$c]=1
  [ "$c" != unlisted ] || hits+=("OWNER unlisted $f")
done

# added-line patterns: a weakened test, a new entry in an allow-list
added="$(git diff -U0 --no-renames "$base"..."$branch" -- . ':!docs' | grep -E '^(\+\+\+ |\+)' || true)"
cur=""
while IFS= read -r line; do
  case "$line" in
    '+++ b/'*) cur="${line#+++ b/}" ;;
    '+++ '*) cur="" ;;
    +*)
      text="${line#+}"
      case "$cur" in
        dev/tests/* | tests/* | */tests/*)
          if grep -Eq 'xfail|pytest\.mark\.skip\b|pytest\.skip\(' <<<"$text"; then
            seen[test-weakening]=1
            hits+=("OWNER test-weakening $cur")
          fi
          ;;
        *)
          if grep -Eq 'MCP_ACTIONS|POLICY_EVENT_TYPES|PAYLOAD_REFS|ALLOWED_[A-Z_]+|allowlist|allow_list' <<<"$text"; then
            seen[allow-list]=1
            hits+=("OWNER allow-list $cur")
          fi
          ;;
      esac
      ;;
  esac
done <<<"$added"

# a merge into the main branch is always the owner's
for main in main origin/main; do
  if git rev-parse --verify -q "$main^{commit}" >/dev/null &&
    [ "$(git rev-parse "$base^{commit}")" = "$(git rev-parse "$main^{commit}")" ]; then
    seen[main-merge]=1
    hits+=("OWNER main-merge $base")
    break
  fi
done

shown=0
declare -A once=()
for ((i = 0; i < ${#hits[@]}; i++)); do
  h="${hits[i]}"
  [ -z "${once[$h]:-}" ] || continue
  once[$h]=1
  if [ "$shown" -lt 20 ]; then echo "${h:0:160}"; fi
  shown=$((shown + 1))
done
if [ "$shown" -gt 20 ]; then echo "+$((shown - 20)) more"; fi

classes="$(printf '%s\n' "${!seen[@]}" | sort | paste -sd, -)"
verdict=AUTO
[ "$shown" -eq 0 ] || verdict=OWNER
echo "approval-class: $verdict classes=${classes:-none} files=${#files[@]}"
[ "$verdict" = AUTO ]
