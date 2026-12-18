#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Invoked only in the isolated build container.
set -euo pipefail
test "$(uname -m)" = x86_64
if test "$MODE" = probe; then
    bash /p/scripts/prepare.sh
    make -s -C /k/linux -j2 net/ipv6/netfilter/nf_conntrack_reasm.o drivers/misc/mediatek/ccmni/ccmni.o net/core/gro.o net/core/dev.o drivers/misc/mediatek/eccci/ mediatek/mt6890-meteor2.dtb
    exec python3 -IB /test.py /k/linux
fi
bash /p/scripts/build.sh
python3 -IB /test.py /k/linux
cd /p/out/openwrt
grep -Fx "CONFIG_MODULE_SIG_FORCE=y" config
grep -Fx "CONFIG_INITRAMFS_SOURCE=\"\"" config
grep -Fx "CONFIG_EXTRA_FIRMWARE=\"\"" config
fdtget mt6890-meteor2.dtb / compatible | grep -Fw telstra,meteor2
fdtget mt6890-meteor2.dtb /chosen bootargs | grep -Fw root=/dev/mmcblk0p28
for module in modules/{mt76,mt76-connac-lib,mt7915e}.ko; do
    test -n "$(modinfo -F signer "$module")"
    test "$(modinfo -F sig_hashalgo "$module")" = sha256
    test "$(modinfo -F vermagic "$module" | cut -d" " -f1)" = 6.12.122
done
openssl x509 -inform DER -in /k/linux/certs/signing_key.x509 -out module-cert.pem
dpkg-query -W > toolchain.tsv
