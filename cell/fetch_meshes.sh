#!/bin/sh
# The arm's meshes (5 MB of STL) stay out of Git: they are attached to a release of this repository.
set -e
cd "$(dirname "$0")"
[ -d assets ] || curl -fsSL https://github.com/ChierHu/simon-says-simjam/releases/download/meshes-1/xarm6-meshes.tar.gz | tar -xz
