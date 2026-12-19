#!/usr/bin/env bash
# Approval class of a diff (docs/build-spec/approval-matrix.md). Classifies the files changed on <branch>
# since its merge-base with <base> and says who may approve the merge: AUTO (the orchestrator, under the
# owner's delegation, and it logs the verdict) or OWNER (the owner only; the merge waits, dependents stack).
# Security is the point: it fails closed. A path no rule names is `unlisted`; product code in tl-core, tl-api
# and tl-mcp is OWNER unless a glob in dev/approval-auto-paths.txt names it; a test that is not new, a pin
# file, a symlink, a log edit that removes a line are OWNER. When in doubt it says OWNER.
#
# Usage: dev/approval-class.sh <base> <branch> [<logged-sha>]   classify; <base> is the INTEGRATION branch
#        dev/approval-class.sh --tripwire <integration-branch>   count merges and days since the owner review
# Classify output: one line per protected file `OWNER <class> <path>` (at most 20, then `+n more`), then
# `approval-class: AUTO|OWNER classes=<c1,c2,...> files=<n> tip=<40-hex>`. Exit 0 AUTO, 1 OWNER, 2 usage.
# Merge exactly the `tip=` sha, log it in full, and pass it as <logged-sha> at merge time: a moved tip is OWNER.
# <base> must be a branch listed in dev/integration-branches.txt AS COMMITTED ON THE TRUST REF, and its tip must be the
# listed branch's tip. The trust ref is `git config tl.trustref` if set, else the default branch (origin/HEAD, main,
# origin/main, master): a ref no branch under review can move, so a stack parent cannot list itself. A stack parent as
# <base> hides the child inside the parent's approval, so it is OWNER `integration-base`. With no trust ref
# holding the lists, every base is OWNER (the owner merges the lists to the default branch, or sets tl.trustref).
# A <base> at the tip of a default branch (main, master, origin/HEAD, `default` lines of that file, git config
# tl.mainbranch) is OWNER `main-merge`: tip equality, not the name `main`.
# Tripwire: exit 1 at 8 first-parent commits (merges, and fast-forwarded commits: merge with --no-ff) or 7 days
# after the last `- <date> · owner-review · <sha>` line of docs/reports/APPROVALS.md on <integration-branch>, counted from
# the commit that added the line, and when that line is missing or its sha is not an ancestor. Any git failure is exit 2.
# Protected classes: schema migration baseline words core-interface money access security allow-list permission-pin
# dependency gates-and-rules unlisted test-weakening main-merge integration-base core-product symlink mode-change
# tip-moved approvals-log empty-diff config. Safe classes: docs tests dev src.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2

usage() {
  echo "usage: dev/approval-class.sh <base> <branch> [<logged-sha>] | --tripwire <integration-branch>" >&2
  exit 2
}

rev() { git rev-parse --verify -q "$1^{commit}" 2>/dev/null || true; }

# ---------------------------------------------------------------------------------------------- tripwire
tripwire() {
  local ref="$1" log line sha anchor ts now commits days verdict=OK why=""
  [ -n "$(rev "$ref")" ] || {
    echo "approval-class: unknown ref: $ref" >&2
    exit 2
  }
  log="$(git show "$ref:docs/reports/APPROVALS.md" 2>/dev/null || true)"
  line="$(grep -E '^- [0-9]{4}-[0-9]{2}-[0-9]{2} · owner-review · [0-9a-f]{7,40}( |$)' <<<"$log" | tail -n 1 || true)"
  if [ -z "$line" ]; then
    echo "tripwire: HIT no '- <date> · owner-review · <sha>' line in docs/reports/APPROVALS.md on $ref"
    exit 1
  fi
  sha="$(sed -E 's/^- [0-9-]+ · owner-review · ([0-9a-f]+).*/\1/' <<<"$line")"
  if [ -z "$(rev "$sha")" ] || ! git merge-base --is-ancestor "$sha" "$ref" 2>/dev/null; then
    echo "tripwire: HIT owner-review sha $sha is not a commit on $ref"
    exit 1
  fi
  # count from the commit that added the line (the line cannot name its own commit), else from the sha
  anchor="$(git log --first-parent -S"$line" --format=%H -n 1 "$ref" -- docs/reports/APPROVALS.md)" || exit 2
  [ -n "$anchor" ] || anchor="$sha"
  commits="$(git rev-list --first-parent --count "$anchor..$ref")" || exit 2
  ts="$(git show -s --format=%ct "$sha")"
  now="$(date +%s)"
  days=$(((now - ts) / 86400))
  if [ "$commits" -ge 8 ]; then
    verdict=HIT
    why=" (8 commits: stop merging AUTO items, send the owner the digest)"
  fi
  if [ "$((now - ts))" -ge $((7 * 86400)) ]; then
    verdict=HIT
    why="$why (7 days since the owner review)"
  fi
  echo "tripwire: $verdict commits=$commits/8 days=$days/7 since=${sha:0:7} ref=$ref$why"
  [ "$verdict" = OK ]
}

[ $# -ge 1 ] || usage
case "$1" in
  -h | --help) usage ;;
  --tripwire)
    [ $# -eq 2 ] || usage
    tripwire "$2"
    exit $?
    ;;
esac
[ $# -eq 2 ] || [ $# -eq 3 ] || usage
base="$1"
branch="$2"
logged="${3:-}"
for ref in "$base" "$branch"; do
  if [ -z "$(rev "$ref")" ]; then
    echo "approval-class: unknown ref: $ref" >&2
    exit 2
  fi
done
tip="$(rev "$branch")"
basesha="$(rev "$base")"
if ! mb="$(git merge-base "$basesha" "$tip" 2>/dev/null)"; then
  echo "approval-class: no merge base for $base and $branch" >&2
  exit 2
fi

# lists are read from the trust ref as committed, so neither the branch under review nor a stack parent can extend them
trust="$(git config --get tl.trustref 2>/dev/null || true)"
trustsha=""
if [ -n "$trust" ] && [ -z "$(rev "$trust")" ]; then
  echo "approval-class: tl.trustref does not resolve: $trust" >&2
  exit 2
fi
for c in ${trust:+"$trust"} origin/HEAD main origin/main master origin/master; do
  trustsha="$(rev "$c")"
  [ -z "$trustsha" ] || break
done
base_file() { [ -z "$trustsha" ] || git show "$trustsha:$1" 2>/dev/null || true; }
integ_text="$(base_file dev/integration-branches.txt)"
auto_text="$(base_file dev/approval-auto-paths.txt)"

# ref_tips <kind>: the commits of the branches the integration file names with <kind> (integration|default)
ref_tips() {
  local kind="$1" k name
  while read -r k name _; do
    [ "$k" = "$kind" ] && [ -n "$name" ] || continue
    rev "$name"
    rev "origin/$name"
  done <<<"$integ_text"
}
is_integration_base() {
  local t
  while read -r t; do
    [ -n "$t" ] && [ "$t" = "$basesha" ] && return 0
  done < <(ref_tips integration)
  return 1
}
is_default_tip() {
  local t
  while read -r t; do
    [ -n "$t" ] && [ "$t" = "$basesha" ] && return 0
  done < <(
    ref_tips default
    rev main
    rev master
    rev origin/main
    rev origin/master
    rev origin/HEAD
    for c in $(git config --get-all tl.mainbranch 2>/dev/null || true); do rev "$c"; done
  )
  return 1
}

# auto_listed <path>: is it named by a glob of dev/approval-auto-paths.txt (a module allow-list)? A glob must
# start `packages/tl-`, so a bare `*` grants nothing (a git path never holds `..`, so a climbing glob matches none).
auto_listed() {
  local pat
  while IFS= read -r pat; do
    pat="${pat%%#*}"
    pat="${pat%"${pat##*[![:space:]]}"}"
    case "$pat" in packages/tl-* ) ;; *) continue ;; esac
    # shellcheck disable=SC2254
    case "$1" in $pat) return 0 ;; esac
  done <<<"$auto_text"
  return 1
}

# path_class <path>: prints the protected class of one path, or nothing (first match wins)
path_class() {
  local p="$1"
  # config and instruction files: git attributes (they can hide a patch), dotfiles and tool config in any package
  case "$p" in
    .gitattributes | */.gitattributes | .claude/* | */.claude/* | .github/*) echo gates-and-rules; return ;;
    .* | */.[!/]* | */justfile* | */CLAUDE.md | uv.toml | */uv.toml | *ruff.toml | pyrightconfig* | */pyrightconfig* | \
      setup.py | */setup.py | Pipfile* | */Pipfile* | environment*.yml | */environment*.yml | Makefile | */Makefile | \
      MANIFEST.in | */MANIFEST.in | *.pth | */sitecustomize.py | */usercustomize.py)
      echo config; return ;;
  esac
  # a toml or json file at the top of a package or of a module package is tool or build config
  if [[ "$p" =~ ^packages/(tl-modules/)?[^/]+/[^/]+\.(toml|json)$ && ! "$p" =~ /(pyproject\.toml|package(-lock)?\.json)$ ]]; then
    echo config
    return
  fi
  # data files of the permission pins: anything in tests/tools that is not a test
  case "$p" in
    tests/tools/test_*.py) ;;
    tests/tools/*) case "$p" in *baseline*) ;; *) echo permission-pin; return ;; esac ;;
  esac
  case "$p" in
    # the rules and the gates themselves: a change here is never the orchestrator's to approve
    .claude/* | .github/* | AGENTS.md | CLAUDE.md | */AGENTS.md | justfile | */justfile) echo gates-and-rules; return ;;
    docs/reference/openapi.baseline.json) echo baseline; return ;;
    docs/reference/access-words*) echo words; return ;;
    # process docs, decisions, the brief and the templates are the rules (matrix section 2)
    docs/build-spec/DEFERRED.md) return ;; # a log: removed lines are caught below
    docs/build-spec/* | docs/brief-*.md | docs/adr/* | docs/templates/*) echo gates-and-rules; return ;;
    docs/*) return ;; # the rest of docs is safe
    # baselines (a refresh blesses a break) and the derived pin manifest (it holds permission counts)
    packages/tl-schema/compat/* | tests/tools/*baseline* | */*.baseline.json | tests/pins/manifest.json)
      echo baseline; return ;;
    tests/pins/allow.txt | *allow-list* | *allowlist*) echo allow-list; return ;;
    # pins that hold permissions: deleting a line or a row makes a command agent-proposable, a count hides a new one
    tests/pins/* | tests/tools/proposable_exclusions.toml | tests/tools/delegation_marks.toml | \
      tests/tools/proposable_undecided.txt | tests/tools/prehook_lines.toml | */__snapshots__/* | *.raw | *.ambr)
      echo permission-pin; return ;;
    pyproject.toml | */pyproject.toml | uv.lock | */uv.lock | *.lock | package.json | */package.json | \
      package-lock.json | */package-lock.json | */package*.json | requirements*.txt | */requirements*.txt | \
      */constraints*.txt | *docker-compose* | *Dockerfile*) echo dependency; return ;;
    schema/* | packages/tl-schema/src/tl_schema/generated/*) echo schema; return ;;
    packages/tl-lake/*.sql) ;;
    *migration* | *upcast* | *backfill* | *.sql) echo migration; return ;;
    packages/tl-core/src/tl_core/links/vocabulary.py | packages/tl-tui/src/tl_tui/*_text.py | \
      packages/tl-web/src/tl_web/*words* | packages/tl-web/src/tl_web/*text*.py) echo words; return ;;
    packages/tl-core/src/tl_core/auth/* | *access_words* | *agent_scope* | *module_grants* | \
      packages/tl-modules/*/src/*/names.py | packages/tl-modules/*/src/*/module.py | \
      packages/tl-modules/*/src/*/roles.py | \
      packages/tl-api/src/tl_api/routes/auth.py | packages/tl-api/src/tl_api/routes/admin.py | \
      packages/tl-api/src/tl_api/routes/requisitions.py | packages/tl-api/src/tl_api/auth.py | \
      packages/tl-api/src/tl_api/tokens.py | packages/tl-api/src/tl_api/ratelimit.py | \
      packages/tl-core/src/tl_core/workflow/roles.py | packages/tl-core/src/tl_core/services/agent_*.py | \
      packages/tl-mcp/src/tl_mcp/identity.py | packages/tl-mcp/src/tl_mcp/*_tools.py | \
      packages/tl-mcp/src/tl_mcp/server.py | \
      packages/tl-cli/src/tl_cli/session.py | packages/tl-cli/src/tl_cli/login.py | \
      packages/tl-cli/src/tl_cli/admin*.py | \
      packages/tl-core/src/tl_core/feed/cards.py) echo access; return ;;
    *confidential* | *walk* | */test_hidden_sql_size.py | *conftest*.py | pytest.ini | */pytest.ini | tox.ini | \
      */tox.ini | setup.cfg | */setup.cfg | .coveragerc | packages/tl-core/src/tl_core/viewer/bytes_token.py | \
      packages/tl-core/src/tl_core/webhooks/* | packages/tl-api/src/tl_api/inbound.py | \
      packages/tl-core/src/tl_core/integration/inbound/* | packages/tl-lake/src/tl_lake/guard.py | \
      packages/tl-mcp/src/tl_mcp/dev/guard.py | *secret*) echo security; return ;;
    packages/tl-core/src/tl_core/modules.py | packages/tl-core/src/tl_core/intent.py | \
      packages/tl-core/src/tl_core/uow.py | packages/tl-core/src/tl_core/actions.py | \
      packages/tl-core/src/tl_core/ledger/* | packages/tl-core/src/tl_core/numbering/* | \
      packages/tl-core/src/tl_core/proposals/* | packages/tl-core/src/*contract*.py | packages/tl-adapters/* | \
      packages/tl-api/src/tl_api/openapi.py) echo core-interface; return ;;
    packages/tl-modules/cost/* | packages/*/src/*money* | packages/*/src/*currency* | packages/*/src/*price* | \
      packages/*/src/*invoice* | packages/*/src/*payment*) echo money; return ;;
    # Structural rule: every protected-NAME rule above runs first; the safe roots come last, so a demo, seed or
    # tour path can never shadow a dependency, migration, baseline, instruction or security rule.
    dev/demos/* | dev/seed/* | dev/tour/*) ;;
    # shared dev tooling and the gates' own tests
    dev/tools/scan_secrets.py) echo security; return ;;
    dev/tests/* | dev/*.sh | dev/lib/* | dev/tools/* | dev/integration-branches.txt | dev/approval-auto-paths.txt)
      echo gates-and-rules; return ;;
  esac
}

# safe_class <path>: the class of a path no protected rule names; `unlisted` when no safe root holds it
safe_class() {
  case "$1" in
    dev/demos/* | dev/seed/* | dev/tour/*) echo dev ;;
    dev/*) echo unlisted ;;
    tests/* | */tests/*) echo tests ;;
    docs/*) echo docs ;;
    packages/*) echo src ;;
    *) echo unlisted ;;
  esac
}

is_test() {
  case "$1" in dev/tests/* | tests/* | */tests/*) return 0 ;; esac
  return 1
}

WEAKEN='xfail|skip|collect_ignore|deselect|pytest_ignore_collect|pytest_collection_modifyitems|--ignore|addopts'
ALLOW='MCP_ACTIONS|POLICY_EVENT_TYPES|PAYLOAD_REFS|ALLOWED_[A-Z_]+|allowlist|allow_list|allow-list'

declare -A seen=() once=()
hits=()
nfiles=0
add_hit() { # class path
  seen[$1]=1
  hits+=("OWNER $1 $2")
}
# img_has <rev> <path> <regex>: does the file at <rev> match the regex anywhere (the whole file, not only changed lines)
img_has() { git show "$1:$2" 2>/dev/null | grep -E -e "$3" >/dev/null; }
img_count() { { git show "$1:$2" 2>/dev/null | grep -Ec -e "$3"; } || true; }

# the files, from `git diff --raw -z`: names are never parsed out of patch text, so a spoofed `+++ b/` line cannot move a hit
# a failed git (a missing object) is exit 2, never an empty list: mapfile on a process substitution would hide it.
# --text: a branch-added `.gitattributes` (`* -diff`) must not turn a patch into "Binary files differ".
rawfile="$(mktemp)"
trap 'rm -f "$rawfile"' EXIT
git diff --raw -z --no-renames --no-abbrev --no-ext-diff --no-textconv --text "$mb" "$tip" >"$rawfile" || {
  echo "approval-class: git diff failed for $base and $branch" >&2
  exit 2
}
mapfile -d '' -t raw <"$rawfile"
for ((i = 0; i + 1 < ${#raw[@]}; i += 2)); do
  meta="${raw[i]}"
  f="${raw[i + 1]}"
  [ -n "$f" ] || continue
  nfiles=$((nfiles + 1))
  read -r om nm _ _ st <<<"${meta#:}"
  st="${st:0:1}"
  # a symlink or submodule can point a safe path at a protected one; a mode change slips past path rules
  case "$om $nm" in *120000* | *160000*)
    add_hit symlink "$f"
    continue
    ;;
  esac
  if [ "$st" = M ] && [ "$om" != "$nm" ]; then
    add_hit mode-change "$f"
    continue
  fi

  # this file's own patch body (hunk lines only: the header and its `+++ b/` line are dropped)
  patch="$(git diff -U0 --no-renames --no-ext-diff --no-textconv --text "$mb" "$tip" -- ":(literal)$f")" || {
    echo "approval-class: git diff failed for $f" >&2
    exit 2
  }
  patch="$(sed -n '/^@@/,$p' <<<"$patch")"
  added="$(grep -E '^\+' <<<"$patch" | cut -c2- || true)"
  gone="$(grep -E '^-' <<<"$patch" | cut -c2- || true)"
  protected="$(path_class "$f" | head -n 1)"

  # a NEW walk or confidentiality test is a stronger test; an edit of an existing one is the owner's to read
  if [ "$protected" = security ] && is_test "$f" && [ "$st" = A ]; then
    case "$f" in *conftest*.py | */test_hidden_sql_size.py | *pytest.ini | *tox.ini | *setup.cfg) ;; *) protected="" ;; esac
  fi
  if [ -n "$protected" ]; then
    add_hit "$protected" "$f"
    continue
  fi

  # the log files: lines only ever get added; a removed line rewrites history, an owner-review line resets the tripwire
  case "$f" in
    docs/reports/APPROVALS.md | docs/build-spec/DEFERRED.md)
      if [ -n "$gone" ] || [ "$st" = D ]; then add_hit approvals-log "$f"; fi
      if grep -Eq 'owner-review' <<<"$added"; then add_hit approvals-log "$f"; fi
      ;;
  esac

  if is_test "$f"; then
    # permission count pins that live inside an ordinary test file
    case "$f" in
      packages/tl-api/tests/test_api_proposals.py)
        if grep -Eq '==[[:space:]]*[0-9]+' <<<"$added$gone"; then add_hit permission-pin "$f"; fi
        ;;
    esac
    weak=0
    if [ "$st" = D ]; then weak=1; fi
    if grep -Eq -e "$WEAKEN" <<<"$added"; then weak=1; fi
    # a removed test that is not back in the file, a module-level def written twice (the later one shadows the first)
    while IFS= read -r line; do
      name="$(sed -nE 's/^[[:space:]]*(async )?def (test_[A-Za-z0-9_]+).*/\2/p' <<<"$line")"
      [ -n "$name" ] || continue
      [ "$st" = D ] || [ "$(img_count "$tip" "$f" "^[[:space:]]*(async )?def $name\\b")" -gt 0 ] || weak=1
    done <<<"$gone"
    if [ "$st" != D ]; then
      while IFS= read -r line; do
        head="$(sed -nE 's/^((async )?(def|class) +[A-Za-z0-9_]+).*/\1/p' <<<"$line")"
        [ -n "$head" ] || continue
        [ "$(img_count "$tip" "$f" "^${head}([^A-Za-z0-9_]|\$)")" -le 1 ] || weak=1
      done <<<"$added"
    fi
    if [ "$weak" = 1 ]; then add_hit test-weakening "$f"; fi
  elif [[ "$f" != docs/* ]]; then
    # an allow-list token anywhere in a changed file (before or after), not only on the added lines; docs name them freely
    allow=0
    if [ "$st" != A ] && img_has "$mb" "$f" "$ALLOW"; then allow=1; fi
    if [ "$st" != D ] && img_has "$tip" "$f" "$ALLOW"; then allow=1; fi
    if [ "$allow" = 1 ]; then add_hit allow-list "$f"; fi
  fi

  # product code of the three permission-bearing packages is OWNER unless a module allow-list names the path
  case "$f" in
    packages/tl-core/src/* | packages/tl-api/src/* | packages/tl-mcp/src/*)
      if ! auto_listed "$f"; then
        add_hit core-product "$f"
        continue
      fi
      ;;
  esac
  c="$(safe_class "$f")"
  seen[$c]=1
  [ "$c" != unlisted ] || add_hit unlisted "$f"
done

# a range that changes no file is not a safe diff: it is what a failed read looks like
if [ "$nfiles" -eq 0 ]; then add_hit empty-diff "$branch"; fi

# the merge target
if is_default_tip; then
  add_hit main-merge "$base"
elif ! is_integration_base; then
  add_hit integration-base "$base"
fi
# the merge must be of the sha that was classified and logged
if [ -n "$logged" ]; then
  if [ "${#logged}" -lt 12 ] || [ "${tip#"$logged"}" = "$tip" ]; then add_hit tip-moved "$branch"; fi
fi

shown=0
for ((i = 0; i < ${#hits[@]}; i++)); do
  h="${hits[i]}"
  [ -z "${once[$h]:-}" ] || continue
  once[$h]=1
  if [ "$shown" -lt 20 ]; then h="${h//[[:cntrl:]]/?}"; echo "${h:0:160}"; fi
  shown=$((shown + 1))
done
if [ "$shown" -gt 20 ]; then echo "+$((shown - 20)) more"; fi

classes="$(printf '%s\n' "${!seen[@]}" | sort | paste -sd, -)"
verdict=AUTO
[ "$shown" -eq 0 ] || verdict=OWNER
echo "approval-class: $verdict classes=${classes:-none} files=$nfiles tip=$tip"
[ "$verdict" = AUTO ]
