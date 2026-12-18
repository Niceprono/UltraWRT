#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run in the freshly checked-out port, before copying any device files.
set -euo pipefail
version=6.12.122
pin=9996dbb27157f37ead16b49d64fef540a5a49e87165aeb129dd088d1dfc18f3a
work=$1
image=$2
test ! -e kernel-port/out/openwrt && test ! -L kernel-port/out/openwrt || exit 1
mkdir "$work"
mkdir -p kernel-port/out
grep -Fx "V=$version" kernel-port/scripts/pristine.sh
grep -Fx "PIN=$pin" kernel-port/scripts/pristine.sh
archive="linux-$version.tar.xz"
curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 \
    "https://cdn.kernel.org/pub/linux/kernel/v6.x/$archive" -o "$work/$archive"
# pristine.sh checks the pinned SHA-256 before extraction in the fresh /k.
docker build --platform linux/arm64 -t "$image" kernel-port
owner=$(docker run --rm --network none --platform linux/arm64 -v "$work:/k:ro" "$image" stat -c '%u:%g' /k)
docker run --rm --network none --platform linux/arm64 --user "$owner" \
    -e PROFILE=openwrt -e HOME=/k -e KBUILD_BUILD_USER=ultrawrt -e KBUILD_BUILD_HOST=builder \
    -v "$PWD/kernel-port:/p:ro" -v "$PWD/kernel-port/out:/p/out" -v "$work:/k" \
    "$image" bash /p/scripts/build.sh
