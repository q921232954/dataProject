#!/usr/bin/env bash
# Retrieve the pinned source separately from all model weights.
set -euo pipefail
cd "$(dirname "$0")"
revision=390338d035beb32b5879f14dc10b46d076696098
target=src/OmniShotCut-main
mkdir -p src
if [[ ! -e "$target" ]]; then
    tmpdir=$(mktemp -d src/.omnishotcut.XXXXXX)
    trap 'rm -rf -- "$tmpdir"' EXIT
    git init -q "$tmpdir"
    git -C "$tmpdir" remote add origin https://github.com/UVA-Computer-Vision-Lab/OmniShotCut.git
    git -C "$tmpdir" fetch --depth=1 origin "$revision"
    git -C "$tmpdir" checkout --quiet --detach "$revision"
    mv "$tmpdir" "$target"
fi
if [[ ! -d "$target/.git" ]] || [[ "$(git -C "$target" rev-parse HEAD)" != "$revision" ]]; then
    echo "已有源码目录，请先核对 $target 的版本。原目录已保留。" >&2
    exit 1
fi
python3 offline_shot.py
