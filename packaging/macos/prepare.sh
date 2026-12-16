#!/bin/bash
set -eu
prefix="$1"
resources="$2"
digest="$3"
if [[ -f "$prefix/.ready" ]]; then exit 0; fi
[[ "$digest" =~ ^[0-9a-f]{64}$ ]]
[[ "$prefix" == "$HOME/Library/Application Support/ChemPipe/runtimes/$digest" ]]
actual="$(/usr/bin/shasum -a 256 "$resources/runtime.tar.gz")"
[[ "${actual%% *}" == "$digest" ]]
mkdir -p "$prefix"
# Extraction can be replayed after interruption; relocation must use the final absolute prefix.
/usr/bin/tar -xzf "$resources/runtime.tar.gz" -C "$prefix"
"$prefix/bin/python" -IB "$prefix/bin/conda-unpack"
touch "$prefix/.ready"
