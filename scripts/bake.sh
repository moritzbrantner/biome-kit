#!/usr/bin/env bash
# Bakes a land from its sources into work/out/<name>.glb:
#   scripts/bake.sh <name> [--width 8192] [--samples 16] [--near-samples 24]
# BLENDER names Blender 5.3, PY a Python with requirements.txt. A small one takes minutes, a full one
# about half an hour on eight cores.
set -euo pipefail
cd "$(dirname "$0")/.."
name=$1; shift
width=8192 samples=16 near=24
while [[ $# -gt 1 ]]; do
  case $1 in --width) width=$2 ;; --samples) samples=$2 ;; --near-samples) near=$2 ;; *) echo "unknown: $1" >&2; exit 2 ;; esac
  shift 2
done
py=${PY:-python3}
blend() { "${BLENDER:-blender}" -b --python-exit-code 1 -P "$@" >> "work/bake-$name.log" 2>&1; }
mkdir -p work/baked work/out
: > "work/bake-$name.log"
scale=$("$py" -c "print($width / 8192)")
"$py" bake/fetch.py
"$py" bake/sky.py "$name"
"$py" bake/land.py "$name"
[[ $name == sea ]] || blend bake/scene.py -- "$name" floor "work/baked/$name-floor.npy"
# Colour and light apart: together they need twice the memory.
for part in color light; do
  blend bake/scene.py -- "$name" bake "work/baked/$name" --width "$width" --samples "$samples" --part "$part"
done
[[ $name == sea ]] || blend bake/near.py -- "$name" --samples "$near" --scale "$scale"
[[ $name == sea ]] || blend bake/plants.py -- "$name" --samples "$near"
"$py" bake/finish.py "$name"
"$py" bake/pack.py "$name"
