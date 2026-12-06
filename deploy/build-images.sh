#!/usr/bin/env bash
# Build both images for the VPS (linux/amd64) from this Mac (arm64) and save them as one archive.
#   ./build-images.sh                 -> deploy/dist/stf38-images.tar.gz
# Copy to the VPS and load (no registry needed):
#   scp dist/stf38-images.tar.gz user@VPS:~/
#   ssh user@VPS 'gunzip -c stf38-images.tar.gz | docker load'
set -euo pipefail
cd "$(dirname "$0")"
platform="${PLATFORM:-linux/amd64}"
tag="${TAG:-latest}"

docker build --platform "$platform" -t "stf38-api:$tag" ..
docker build --platform "$platform" -t "stf38-web:$tag" ../../stf-38-frontend

mkdir -p dist
docker save "stf38-api:$tag" "stf38-web:$tag" | gzip > dist/stf38-images.tar.gz
echo "Built for $platform: stf38-api:$tag, stf38-web:$tag"
echo "Archive: $(pwd)/dist/stf38-images.tar.gz ($(du -h dist/stf38-images.tar.gz | cut -f1))"
