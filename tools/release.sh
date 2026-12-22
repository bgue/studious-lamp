#!/usr/bin/env bash
# One command for a viewer release, the steps of README.md "Single file and zip" in order. Run from anywhere; it works in the repo it lives in.
#   bash tools/release.sh vN --out DIR [--check] [--no-smoke] [--no-field-sample] [--trailer 'Key: value' ...] [--dry-run]
#   vN             the release number; must be the last released number (tools/viewer-release.txt) plus 1, which is what release_viewer.sh assigns
#   --out DIR      where the files go (required): the viewer html, xray-ref-vN-source.zip, xray-sample-house-vN.html, xray-sample-process-plant-vN.html
#   --check        first run `npx tsc --noEmit -p .` and `npx vitest run` in web/ (without it they are expected to have passed already)
#   --no-smoke     skip `npm run smoke:fast -- --port 5951`
#   --no-field-sample   skip the two sample field pages (needs Playwright and a few seconds of a browser)
#   --trailer T    a line added at the end of every commit message made here (repeatable); also RELEASE_TRAILERS, one trailer per line.
#                  Nothing is added on its own: no author, session or tool names are built in.
#   --dry-run      check what can be checked (clean tree, number, changelog) and print the steps; change nothing
# Steps: smoke; CHANGELOG.md "## Unreleased" -> "## vN - date" (commit "Changelog: vN"); RELEASE=1 build; release_viewer.sh; commit "Release vN"
# (tools/viewer-release.txt, xray-viewer.html); the source zip; a new empty "## Unreleased" (commit "Changelog: reopen Unreleased"); the field sample.
# It stops at the first failure and says which step; commits already made stay (git log shows them). It never pushes: the last lines give the command.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

usage() { sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' >&2; exit 1; }
die() { echo "release: $*" >&2; exit 1; }

VER="" OUT="" CHECK=0 SMOKE=1 FIELD=1 DRY=0
TRAILERS=()
if [ -n "${RELEASE_TRAILERS:-}" ]; then
  while IFS= read -r line; do [ -n "$line" ] && TRAILERS+=("$line"); done <<< "$RELEASE_TRAILERS"
fi
while [ $# -gt 0 ]; do
  case "$1" in
    --out) [ $# -ge 2 ] || die "--out needs a directory"; OUT="$2"; shift 2 ;;
    --out=*) OUT="${1#--out=}"; shift ;;
    --trailer) [ $# -ge 2 ] || die "--trailer needs a line"; TRAILERS+=("$2"); shift 2 ;;
    --check) CHECK=1; shift ;;
    --no-smoke) SMOKE=0; shift ;;
    --no-field-sample) FIELD=0; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage ;;
    -*) die "unknown option $1" ;;
    *) [ -z "$VER" ] || die "one version only (got $VER and $1)"; VER="$1"; shift ;;
  esac
done
[ -n "$VER" ] || usage
[[ "$VER" =~ ^v[0-9]+$ ]] || die "the version looks like v60; got '$VER'"
[ -n "$OUT" ] || die "--out DIR is required"
N="${VER#v}"

# ---- checks (read only; they run in a dry run too)
LAST="$(tr -dc '0-9' < tools/viewer-release.txt 2>/dev/null || true)"
LAST="${LAST:-0}"
[ "$N" -gt "$LAST" ] || die "$VER is not greater than the last release, v$LAST (tools/viewer-release.txt)"
[ "$N" -eq $((LAST + 1)) ] || die "the next release is v$((LAST + 1)): release_viewer.sh adds 1 to v$LAST, so $VER would not match the build"
dirty() { git status --porcelain --untracked-files=normal -- . ':!web/bench/*.png'; }
[ -z "$(dirty)" ] || { echo "release: the working tree is not clean (web/bench/*.png aside):" >&2; dirty >&2; exit 1; }
[ "$(sed -n 6p CHANGELOG.md)" = "## Unreleased" ] || die "CHANGELOG.md line 6 is not '## Unreleased'"
if ! awk 'NR>6 && /^## /{exit} NR>6 && /[^[:space:]]/{found=1} END{exit !found}' CHANGELOG.md; then die "the Unreleased section of CHANGELOG.md is empty: write the release notes first"; fi
git rev-parse --git-dir >/dev/null 2>&1 || die "not a git repository"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
OUT_ABS="$(realpath -m "$OUT")"
[ "$DRY" -eq 1 ] || mkdir -p "$OUT_ABS"
DATE="$(date +%F)"

MSG_TRAILER=""
if [ ${#TRAILERS[@]} -gt 0 ]; then MSG_TRAILER=$'\n'; for t in "${TRAILERS[@]}"; do MSG_TRAILER+=$'\n'"$t"; done; fi

step() { STEP="$*"; echo "== $STEP"; }
trap 'rc=$?; if [ $rc -ne 0 ] && [ "${STEP:-}" != "" ]; then echo "release: stopped at: $STEP (exit $rc). Commits already made are kept: git log --oneline -5" >&2; fi' EXIT
STEP=""
run() { if [ "$DRY" -eq 1 ]; then echo "   would run: $*"; else "$@"; fi; }
commit() { # commit <message> <files...>
  local msg="$1"; shift
  if [ "$DRY" -eq 1 ]; then echo "   would commit '$msg' with: $* (${#TRAILERS[@]} trailer line(s))"; return; fi
  git checkout -- 'web/bench/*.png' 2>/dev/null || true
  git add -- "$@"
  git commit -q -m "$msg$MSG_TRAILER"
}
quiet_kill_port() { local pids; pids="$(lsof -ti "tcp:$1" 2>/dev/null || true)"; [ -z "$pids" ] || echo "$pids" | xargs -r kill; }

echo "release $VER ($DATE) on $BRANCH, out $OUT_ABS"
[ "$DRY" -eq 1 ] && echo "(dry run: nothing is changed)"

if [ "$CHECK" -eq 1 ]; then
  step "1a. type check and unit tests (web/)"
  run bash -c 'cd web && npx tsc --noEmit -p . && npx vitest run'
fi
if [ "$SMOKE" -eq 1 ]; then
  step "1. smoke:fast on port 5951"
  run bash -c 'cd web && npm run smoke:fast -- --port 5951'
else echo "== 1. smoke skipped (--no-smoke)"; fi

step "2. CHANGELOG.md: '## Unreleased' -> '## $VER - $DATE'"
run sed -i "6s/^## Unreleased$/## $VER - $DATE/" CHANGELOG.md
commit "Changelog: $VER" CHANGELOG.md

step "3. build with RELEASE=1 (web/)"
run bash -c 'cd web && RELEASE=1 npm run bundle'

step "4. name the viewer: tools/release_viewer.sh $OUT_ABS"
HTML="xray-viewer-$VER-<date>-<hash>.html"
if [ "$DRY" -eq 0 ]; then
  HTML="$(basename "$(bash tools/release_viewer.sh "$OUT_ABS" | tail -n 1)")"
  echo "   $HTML"
else echo "   would run: bash tools/release_viewer.sh $OUT_ABS  (names $HTML)"; fi

step "5. commit 'Release $VER' (tools/viewer-release.txt, xray-viewer.html)"
commit "Release $VER" tools/viewer-release.txt xray-viewer.html

step "6. source zip"
run env "XRAY_VIEWER_NAME=$HTML" bash tools/make_zip.sh "$OUT_ABS/xray-ref-$VER-source.zip"

step "7. CHANGELOG.md: new empty '## Unreleased'"
run sed -i '6i ## Unreleased\n' CHANGELOG.md
commit "Changelog: reopen Unreleased" CHANGELOG.md

if [ "$FIELD" -eq 1 ]; then
  step "8. sample field pages, house and process plant (web/tools/make-field-sample.mjs, port 5821)"
  run bash -c "cd web && SMOKE_PORT=5821 node tools/make-field-sample.mjs fzk-haus='$OUT_ABS/xray-sample-house-$VER.html' process-plant='$OUT_ABS/xray-sample-process-plant-$VER.html'"
  if [ "$DRY" -eq 1 ]; then echo "   would stop whatever listens on port 5821, by process id"; else quiet_kill_port 5821; fi
else echo "== 8. field sample skipped (--no-field-sample)"; fi

STEP="done"
echo
if [ "$DRY" -eq 1 ]; then echo "dry run over: nothing was changed."; exit 0; fi
echo "release $VER is built and committed on $BRANCH. Files:"
echo "  $OUT_ABS/$HTML"
echo "  $OUT_ABS/xray-ref-$VER-source.zip"
if [ "$FIELD" -eq 1 ]; then echo "  $OUT_ABS/xray-sample-house-$VER.html"; echo "  $OUT_ABS/xray-sample-process-plant-$VER.html"; fi
echo "Not pushed. When you are ready:"
echo "  git -C '$REPO' push origin $BRANCH"
