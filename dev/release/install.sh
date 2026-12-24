#!/usr/bin/env bash
# Install this Throughline release: `tl` and `tl-tui`, with uv (Python 3.12). It lies in the release folder.
#
# Usage: bash install.sh [--force]      --force: replace an installed release (upgrade, roll back)
# First checks SHA256SUMS and the sha256 of every wheel in requirements.txt; a file that does not match stops it
# before anything is installed. Every tl-* package then comes from its file in this folder, never from a
# package index; third-party packages come from your index as usual. It prints the uv command and asks nothing.
set -euo pipefail

case "$#:${1:-}" in
  0:|1:--force) ;;
  *) echo "usage: bash install.sh [--force]" >&2; exit 2 ;;
esac
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if command -v sha256sum >/dev/null 2>&1; then
  sha_cmd=(sha256sum)
else
  sha_cmd=(shasum -a 256)
fi
if ! "${sha_cmd[@]}" -c SHA256SUMS >/dev/null ||
  ! sed -n 's/^\.\/\(.*\.whl\)  # sha256:\([0-9a-f]*\)$/\2  \1/p' requirements.txt | "${sha_cmd[@]}" -c - >/dev/null; then
  echo "install: a file of this folder does not match its sha256; nothing was installed" >&2
  exit 1
fi

cmd=(uv tool install "$@" --python 3.12 tl-cli --with-requirements requirements.txt --with-executables-from tl-tui)
printf 'install: in %q:' "$PWD"
printf ' %q' "${cmd[@]}"
printf '\n'
exec "${cmd[@]}"
