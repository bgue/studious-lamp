#!/usr/bin/env bash
# The kit as one zip for whoever builds the solver: this folder and the formats. bash pack.sh OUT_DIR
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$(mkdir -p "$1" && cd "$1" && pwd)"
tmp="$(mktemp -d)"
k="$tmp/dispatch-solver-kit"
mkdir -p "$k/formats" "$k/bench"
cp "$here"/SPEC.md "$here"/*.py "$k/"
cp "$here"/bench/*.json "$k/bench/"
cp "$here"/../xray-dispatch.linkml.yaml "$here"/../xray-dispatch-problem-1.schema.json "$here"/../xray-dispatch-solution-1.schema.json "$here"/../example-solution.json "$k/formats/"
(cd "$tmp" && zip -qr -X "$out/dispatch-solver-kit.zip" dispatch-solver-kit)
rm -r "$tmp"
echo "$out/dispatch-solver-kit.zip"
