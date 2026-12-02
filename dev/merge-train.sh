#!/usr/bin/env bash
# Merge train (P2-TOOLS-T7, process-v3 rule 7). Merges unit branches into one integration branch, in the
# order given, with `git merge --no-ff`, in a clean worktree. Runs no tests and no heavy command: git only.
#
# Usage: dev/merge-train.sh [--dry-run] --worktree <path> <into-branch> <branch>...
#   --worktree  the worktree that holds <into-branch> checked out (must be clean; the train merges there)
#   --dry-run   prints the order and, per branch, whether it would merge cleanly (git merge-tree, on the
#               tree the earlier clean branches would make); changes no branch and no worktree file
#
# Output: `merged <branch> <sha7>` per success, `conflict <branch> <files>` at the first conflict (the merge
# is aborted, the tree is clean, later branches are not tried), then `train: PASS` or `train: STOPPED`.
# Merge message: `<INC>: merge <unit>`, INC from the integration branch (p2/tools -> P2-TOOLS), unit from
# the branch name without the `<integration>-` prefix (p2/tools-t7-restart -> t7-restart). Trailers are copied
# from the last merge commit on <into-branch>, as the repository convention (a blank line, then the trailers).
# Exit: 0 PASS, 1 STOPPED (or a dry-run conflict), 2 usage or refusal.
#   refused: a dirty tree, a missing branch, the worktree not on <into-branch> (train only), or `main`.
set -euo pipefail

usage() {
  echo "usage: dev/merge-train.sh [--dry-run] --worktree <path> <into-branch> <branch>..." >&2
  exit 2
}
refuse() {
  echo "refused: $*" >&2
  exit 2
}

dry=0
wt=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    --worktree) [ $# -ge 2 ] || usage; wt="$2"; shift 2 ;;
    --worktree=*) wt="${1#--worktree=}"; shift ;;
    -h|--help) usage ;;
    --) shift; break ;;
    -*) echo "merge-train: unknown option: $1" >&2; usage ;;
    *) break ;;
  esac
done
[ -n "$wt" ] || usage
[ $# -ge 2 ] || usage
into="$1"
shift
branches=("$@")

git -C "$wt" rev-parse --is-inside-work-tree >/dev/null 2>&1 || refuse "not a git worktree: $wt"
[ "$into" != main ] || refuse "main is never a train target"
git -C "$wt" rev-parse --verify -q "refs/heads/$into^{commit}" >/dev/null || refuse "missing branch: $into"
for b in "${branches[@]}"; do
  [ "$b" != main ] || refuse "main is never merged by a train"
  git -C "$wt" rev-parse --verify -q "refs/heads/$b^{commit}" >/dev/null || refuse "missing branch: $b"
done
if [ -n "$(git -C "$wt" status --porcelain)" ]; then
  refuse "dirty tree: $wt (commit or stash first)"
fi

if [ "$dry" -eq 0 ]; then
  head_branch="$(git -C "$wt" symbolic-ref -q --short HEAD || true)"
  [ "$head_branch" = "$into" ] || refuse "worktree $wt is on '${head_branch:-a detached HEAD}', not $into"
fi

# Merge message pieces: INC from the integration branch, unit from the branch name.
inc="$(printf '%s' "$into" | tr 'a-z/' 'A-Z-')"
into_base="${into##*/}"
unit_of() {
  local base="${1##*/}"
  case "$base" in
    "$into_base"-*) printf '%s' "${base#"$into_base"-}" ;;
    *) printf '%s' "$base" ;;
  esac
}

# Trailers of the last merge commit on the integration branch (read once, before any merge).
trailers=""
last_merge="$(git -C "$wt" log -1 --merges --format=%H "refs/heads/$into" 2>/dev/null || true)"
if [ -n "$last_merge" ]; then
  trailers="$(git -C "$wt" log -1 --format=%B "$last_merge" | git interpret-trailers --only-trailers --only-input)"
fi

conflict_files() {
  # Conflicted paths of the current merge (call before aborting it).
  git -C "$wt" diff --name-only --diff-filter=U | paste -sd' ' -
}

if [ "$dry" -eq 1 ]; then
  echo "order: ${branches[*]}"
  tip="$(git -C "$wt" rev-parse "refs/heads/$into^{commit}")"
  stopped=0
  for b in "${branches[@]}"; do
    rc=0
    out="$(git -C "$wt" merge-tree --write-tree --name-only --no-messages "$tip" "refs/heads/$b")" || rc=$?
    case "$rc" in
      0)
        tree="$(printf '%s\n' "$out" | sed -n '1p')"
        # A temporary commit (no ref moves) so the next branch is checked against this result.
        tip="$(GIT_AUTHOR_NAME=merge-train GIT_AUTHOR_EMAIL=merge-train@invalid \
          GIT_COMMITTER_NAME=merge-train GIT_COMMITTER_EMAIL=merge-train@invalid \
          git -C "$wt" commit-tree "$tree" -p "$tip" -p "refs/heads/$b" -m "dry-run $b")"
        echo "would-merge $b"
        ;;
      1)
        files="$(printf '%s\n' "$out" | sed -n '2,$p' | sed '/^$/d' | paste -sd' ' -)"
        echo "conflict $b $files"
        stopped=1
        ;;
      *) refuse "merge-tree failed for $b (exit $rc)" ;;
    esac
  done
  if [ "$stopped" -eq 0 ]; then
    echo "train: PASS (dry-run, nothing changed)"
    exit 0
  fi
  echo "train: STOPPED (dry-run, nothing changed)"
  exit 1
fi

msg="$(mktemp)"
trap 'rm -f "$msg"' EXIT
for b in "${branches[@]}"; do
  unit="$(unit_of "$b")"
  printf '%s: merge %s\n' "$inc" "$unit" > "$msg"
  if [ -n "$trailers" ]; then
    printf '\n%s\n' "$trailers" >> "$msg"
  fi
  if git -C "$wt" merge --no-ff -q -F "$msg" "refs/heads/$b" >/dev/null 2>&1; then
    echo "merged $b $(git -C "$wt" rev-parse --short=7 HEAD)"
  else
    files="$(conflict_files)"
    git -C "$wt" merge --abort >/dev/null 2>&1 || true
    if [ -n "$files" ]; then
      echo "conflict $b $files"
    else
      echo "stopped $b: git merge failed without conflicts"
    fi
    echo "train: STOPPED"
    exit 1
  fi
done
echo "train: PASS"
