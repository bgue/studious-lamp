#!/usr/bin/env bash
# What CI prints for a red part (P2-UX1-UR3, UR4): the end of the part log, every thread's stack from a
# pytest-timeout dump (they sit far above the end of the log), and the part's diagnostics file
# (.gate/<part>.diag: free -m before and after, a memory and load sample every 30 s, a line per test file
# a worker started, a line per test over a minute).
# Usage: dev/gate-red-tail.sh <part>
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
part="${1:?usage: dev/gate-red-tail.sh <part>}"
log=".gate/$part.log"
diag=".gate/$part.diag"

echo "::group::tail -n 80 $log"
tail -n 80 "$log" 2>/dev/null || true
echo "::endgroup::"

# every pytest-timeout dump: from its first "Stack of" line, at most 400 lines per dump, at most 3 dumps
if [ -f "$log" ]; then
  echo "::group::thread stacks from the pytest-timeout dumps in $log"
  grep -n -E '^~+ Stack of ' "$log" | cut -d: -f1 | awk 'NR==1 || $1 - prev > 400 { print } { prev = $1 }' | head -n 3 |
    while IFS= read -r start; do
      echo "--- dump at log line $start"
      tail -n "+$start" "$log" | head -n 400
    done
  echo "::endgroup::"
fi

if [ -f "$diag" ]; then
  echo "::group::$diag"
  head -n 12 "$diag"
  echo "..."
  grep -v ' sample ' "$diag" | tail -n 60
  echo "--- lowest available memory and highest load of the samples"
  grep ' sample ' "$diag" | sed -E 's/.*avail_mb=([0-9]+).*load1=([0-9.]+).*/\1 \2/' | sort -n | head -n 1
  grep ' sample ' "$diag" | tail -n 10
  echo "::endgroup::"
fi
