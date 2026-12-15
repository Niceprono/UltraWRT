#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
umask 077
export PATH="$(dirname "$0")/../../python/bin:$PATH"
dest="$1"; sdk="$2"; res="$3"
tmp=$(mktemp -d "$HOME/ultrawrt.XXXXXXXX")
cd "$tmp"
id="uw-$RANDOM-$RANDOM-$$"
export BUILD_CONTAINER="$id" WORK_VOLUME="$id-work" SDK_VOLUME="$id-sdk" BUILD_IMAGE="$id-builder"
clean(){
  docker rm -f "$BUILD_CONTAINER" >/dev/null 2>&1 || :
  docker volume rm "$WORK_VOLUME" "$SDK_VOLUME" >/dev/null 2>&1 || :
  docker image rm "$BUILD_IMAGE" >/dev/null 2>&1 || :
  if [[ "$tmp" == "$HOME"/ultrawrt.???????? ]]; then rm -rf -- "$tmp"; fi
}
trap clean EXIT
echo UW:ARM64
test "$(docker run --rm --platform linux/arm64 debian:trixie-slim uname -m)" = aarch64
export DOCKER_DEFAULT_PLATFORM=linux/arm64
echo UW:GitHub
git clone --quiet https://github.com/dpusta/telstra-5g-modem-2.git src
git -C src checkout --detach 0138e998ad8baaece079ea65aef85bb8138628c6
cp -r "$res/integration" "$res/Profil-initial.json" .
python3 -I integration/preparer.py "$tmp/src"
git -C src apply "$tmp/interface-fr.patch"
cp "$dest/p41.img" "$dest/p39.img" "$dest/admin_ed25519.pub" .
cd src
echo UW:OpenWrt
bash build.sh setup "$tmp/p41.img"
VERSION=8 bash build.sh image
echo UW:Linux-6.12.118
k=kernel-port/out/openwrt
mkdir -p "$k/modules" dl
cd dl
f=telstra-meteor2-6.12.118-owrt15
for n in SHA256SUMS "$f-config" "$f-Image.gz" "$f-modules.tar.gz" "$f-mt6890-meteor2.dtb"; do
 curl -fsSL --retry 3 "https://github.com/dpusta/telstra-5g-modem-2/releases/download/v25.12.6-6.12-owrt15/$n" -o "$n"
done
echo "c455a3bd898fcdaccbe223bf78d3d556b3f6fbe76350739f6dd95681edc696e4  SHA256SUMS" | sha256sum -c -
sha256sum -c SHA256SUMS
cd ..
gzip -dc dl/"$f-Image.gz" > "$k/Image"
cp dl/"$f-config" "$k/config"
cp dl/"$f-mt6890-meteor2.dtb" "$k/mt6890-meteor2.dtb"
mkdir unpack
tar -xzf dl/"$f-modules.tar.gz" -C unpack
find unpack -name '*.ko' -exec cp {} "$k/modules/" \;
bash openwrt612/build-mac.sh out/telstra-image8-PRIVATE.img 20
echo UW:Dropbear
ADMIN_PUB="$tmp/admin_ed25519.pub" SLOTA_HOST_PUB="$tmp/hote-a.known_hosts" SLOTA_HOST_KEY="$tmp/dropbear_ed25519_host_key" bash "$tmp/integration/durcir-rootfs.sh" "$tmp/src/out/telstra-owrt612-20-PRIVATE.img" "$tmp/racine-A.img"
echo UW:boot-A
STOCK_TEXT_OFFSET=1 python3 kernel/make-boot.py --raw "$tmp/p39.img" "$k/Image" "$k/mt6890-meteor2.dtb" "$sdk" "$tmp/boot-A.img"
cd "$tmp"
sha256sum boot-A.img > boot-A.img.sha256
for f in boot-A.img boot-A.img.sha256 racine-A.img racine-A.img.sha256 hote-a.known_hosts dropbear_ed25519_host_key; do
 test ! -e "$dest/$f"
 cp "$f" "$dest/$f"
done
