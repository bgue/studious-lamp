#!/usr/bin/env bash
# Build one wheel per shipped workspace package (all but the dev-only tl-testkit) into dist/release-<version>/, pin our requirements,
# add requirements.txt and install.sh, and write SHA256SUMS (P2-REL-T03, P2-REL-T09).
#
# Usage: dev/release/build.sh
#   The version is the [project] version of packages/tl-cli/pyproject.toml (set by dev/release/set_version.sh).
#   Wheels come from `uv build --all-packages --wheel --out-dir`; the output directory is removed first, so it
#   holds only this build. SHA256SUMS lists those files by bare file name (`sha256sum -c` runs inside the directory).
# Exit: 0 on success; 1 when the version cannot be read or no wheel was built.
# The repository root is the grandparent of this script (dev/release/ -> repo root).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cli_pyproject="$root/packages/tl-cli/pyproject.toml"

if [ ! -f "$cli_pyproject" ]; then
  echo "build: no $cli_pyproject" >&2
  exit 1
fi
version="$(awk '/^\[/ { section = $0 } section == "[project]" && /^version *=/ { sub(/^version *= *"/, ""); sub(/".*$/, ""); print; exit }' "$cli_pyproject")"
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "build: no X.Y.Z version in [project] of $cli_pyproject (got '$version')" >&2
  exit 1
fi

out="$root/dist/release-$version"
rm -rf "$out"
mkdir -p "$out"

cd "$root"
uv build --all-packages --wheel --out-dir "$out"
# tl-testkit (shared test helpers, P2-UX2-TH1) is a dev-only workspace member: it is built with the rest and not shipped.
rm -f "$out"/tl_testkit-*.whl

shopt -s nullglob
wheels=("$out"/*.whl)
shopt -u nullglob
if [ "${#wheels[@]}" -eq 0 ]; then
  echo "build: no wheel written to $out" >&2
  exit 1
fi

# Our own requirements get `==$version` (in the wheels only), and requirements.txt lists every wheel by file
# and sha256 (P2-REL-T09 round 2): no tl-* name is ever looked up in a package index.
python3 -I "$root/dev/release/release_files.py" "$out" "$version"
cp "$root/dev/release/install.sh" "$out/install.sh"

if command -v sha256sum >/dev/null 2>&1; then
  sha_cmd=(sha256sum)
else
  sha_cmd=(shasum -a 256)
fi
(cd "$out" && "${sha_cmd[@]}" -- *.whl requirements.txt install.sh > SHA256SUMS)

echo "build: ${#wheels[@]} wheels in dist/release-$version (version $version)"
