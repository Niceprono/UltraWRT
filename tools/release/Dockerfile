# SPDX-License-Identifier: GPL-2.0-only
FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
# Ubuntu and Debian hosts provide the system CA bundle during the build only.
# Snapshot authentication by Debian archive keys remains mandatory.
RUN --mount=type=secret,id=ca,mode=0444,required=true \
    set -eu; \
    rm /etc/apt/sources.list.d/debian.sources; \
    echo 'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/20261201T000000Z/ trixie main' > /etc/apt/sources.list; \
    apt-get -o Acquire::https::CaInfo=/run/secrets/ca update; \
    apt-get -o Acquire::https::CaInfo=/run/secrets/ca install -y --no-install-recommends \
        bc bison busybox-static ca-certificates cpio device-tree-compiler \
        flex gcc gcc-aarch64-linux-gnu kmod libc6-dev libelf-dev libssl-dev make openssl python3 rsync xz-utils; \
    rm -rf /var/lib/apt/lists/*
WORKDIR /k
