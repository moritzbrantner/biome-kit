#!/usr/bin/env bash
# Publishes work/out/*.glb as a new release: scripts/release.sh v2 "What is new". A release never changes.
set -euo pipefail
cd "$(dirname "$0")/.."
tag=$1 notes=$2
[[ -z "$(git status --porcelain)" ]] || { echo "commit first: a release names the recipes that made it" >&2; exit 1; }
cd work/out
sha256sum canyon.glb sea.glb snow.glb > SHA256SUMS
gh release create "$tag" --title "Biome kit $tag" --notes "$notes" canyon.glb sea.glb snow.glb SHA256SUMS
echo "SHA256SUMS: $(sha256sum SHA256SUMS | cut -d' ' -f1)"
gh workflow run pages.yml --ref main
