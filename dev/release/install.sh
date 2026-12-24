#!/usr/bin/env bash
# Install this Throughline release: `tl` and `tl-tui`, with uv (Python 3.12). It lies in the release folder.
#
# Usage: bash install.sh [--force]      --force: replace an installed release (upgrade, roll back)
# First it refuses a requirements.txt that holds anything but comments and wheel lines, or does not name exactly
# the wheels of this folder, and a SHA256SUMS that leaves one of them out; then it checks SHA256SUMS and the sha256
# of every wheel in requirements.txt. A refusal stops it before anything is installed. Every tl-* package then comes
# from its file in this folder, never from a package index; third-party packages come from your index as usual.
# It prints the uv command and asks nothing. The sums lie in the same folder, unsigned: they show damage, not origin.
set -euo pipefail

case "$#:${1:-}" in
  0:|1:--force) ;;
  *) echo "usage: bash install.sh [--force]" >&2; exit 2 ;;
esac
CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

refuse() {
  echo "install: $1; nothing was installed" >&2
  exit 1
}

if command -v sha256sum >/dev/null 2>&1; then
  sha_cmd=(sha256sum)
else
  sha_cmd=(shasum -a 256)
fi

[ -f requirements.txt ] && [ -f SHA256SUMS ] || refuse "requirements.txt or SHA256SUMS is missing"

# Only comments of printable ASCII (no hidden line break, no continuation) and `./tl_*.whl  # sha256:<hex>`.
good='^(#([[:print:]]*[^\\[:cntrl:]])?|\./tl_[A-Za-z0-9_.+-]*\.whl  # sha256:[0-9a-f]{64})$'
if LC_ALL=C grep -aEvq "$good" requirements.txt || LC_ALL=C grep -aq '[^ -~]' requirements.txt; then
  refuse "requirements.txt has a line that is not a wheel of this folder"
fi

listed="$(sed -n 's/^\.\/\(.*\.whl\)  # sha256:.*$/\1/p' requirements.txt | LC_ALL=C sort -u)"
present="$(printf '%s\n' *.whl | LC_ALL=C sort -u)"
[ "$listed" = "$present" ] || refuse "requirements.txt does not list exactly the wheels of this folder"

summed="$(sed -n 's/^[0-9a-fA-F]\{64\} [ *]//p' SHA256SUMS)"
while IFS= read -r name; do
  grep -Fxq -- "$name" <<<"$summed" || refuse "SHA256SUMS does not cover $name"
done <<<"requirements.txt
$present"

if ! "${sha_cmd[@]}" -c SHA256SUMS >/dev/null ||
  ! sed -n 's/^\.\/\(.*\.whl\)  # sha256:\([0-9a-f]*\)$/\2  \1/p' requirements.txt | "${sha_cmd[@]}" -c - >/dev/null; then
  refuse "a file of this folder does not match its sha256"
fi

cmd=(uv tool install "$@" --python 3.12 tl-cli --with-requirements requirements.txt --with-executables-from tl-tui)
printf 'install: in %q:' "$PWD"
printf ' %q' "${cmd[@]}"
printf '\n'
exec "${cmd[@]}"
