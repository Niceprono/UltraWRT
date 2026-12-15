#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Exercise ARM64 ash and awk with fixture tools and the host kernel only.
set -eu
[ "$#" -eq 2 ] || { echo "Usage: $0 PINNED_PORT STATIC_BUSYBOX_AARCH64" >&2; exit 2; }
cd "$(dirname "$0")/.."
qemu=$(command -v qemu-aarch64)
box=$(realpath "$2")
case "$qemu$box" in *[!A-Za-z0-9./_+-]*) echo "Use simple absolute paths" >&2; exit 2;; esac
"$qemu" "$box" sh -c 'exit 0'
d=$(mktemp -d)
trap 'rm -f "$d/sh"; rmdir "$d"' EXIT
printf '#!/bin/sh\nexec "%s" "%s" "${0##*/}" "$@"\n' "$qemu" "$box" > "$d/sh"
chmod 700 "$d/sh"
BUSYBOX=$d/sh python3 -IB tests/status.py
PROFILE_SHELL=$d/sh python3 -IB integration/network/test_profile.py
ULTRA_TEST_SH=$d/sh python3 -IB integration/mobile/test_mobile.py "$1"
