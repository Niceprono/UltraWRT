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
  docker image rm "$id-kernel" "$BUILD_IMAGE" >/dev/null 2>&1 || :
  if [[ "$tmp" == "$HOME"/ultrawrt.???????? ]]; then rm -rf -- "$tmp"; fi
}
trap clean EXIT
# Default to local compilation. An explicitly selected kit must authenticate.
case "$#" in
  3) ;;
  6)
    echo UW:Verify-6.12.122
    python3 -IB "$res/tools/release/bundle.py" verify "$4" "$5" --stage "$tmp/verified" --revision "$6"
    ;;
  *) exit 2 ;;
esac
echo UW:ARM64
test "$(docker run --rm --platform linux/arm64 debian:trixie-slim uname -m)" = aarch64
export DOCKER_DEFAULT_PLATFORM=linux/arm64
echo UW:GitHub
git clone --quiet --no-checkout -c core.autocrlf=false https://github.com/dpusta/telstra-5g-modem-2.git src
git -C src checkout --detach 03986f7b23443897ffd5282b7848933e825eb063
test "$(git -C src rev-parse HEAD)" = 03986f7b23443897ffd5282b7848933e825eb063
test "$(git -C src rev-parse HEAD:kernel-port)" = 6ba8a958cb02fb6afec99873645d9764de439699
cp -r "$res/integration" "$res/Profil-initial.json" .
python3 -I integration/preparer.py "$tmp/src"
git -C src apply --check "$tmp/interface-fr.patch"
git -C src apply "$tmp/interface-fr.patch"
test -x src/openwrt612/files/usr/sbin/ultra-mobile
test -x src/openwrt612/files/usr/sbin/ultra-extensions
echo UW:Linux-6.12.122
k=kernel-port/out/openwrt
(
  cd src
  if [ "$#" = 6 ]; then
    test ! -e "$k" && test ! -L "$k" || exit 1
    mkdir -p kernel-port/out
    mv "$tmp/verified" "$k"
  else
    git apply "$tmp/integration/UltraWRT-6.12.122.patch"
    bash "$tmp/integration/kernel/build-local.sh" "$tmp/k" "$id-kernel"
  fi
  python3 -IB "$res/tools/release/bundle.py" check-output "$k"
)
cp "$dest/p41.img" "$dest/p39.img" "$dest/admin_ed25519.pub" .
cd src
echo UW:OpenWrt
bash build.sh setup "$tmp/p41.img"
test -s out/telstra-bands && test -x out/telstra-bands || exit 1
VERSION=8 bash build.sh image
bash openwrt612/build-mac.sh out/telstra-image8-PRIVATE.img 22
echo UW:Dropbear
ADMIN_PUB="$tmp/admin_ed25519.pub" SLOTA_HOST_PUB="$tmp/hote-a.known_hosts" SLOTA_HOST_KEY="$tmp/dropbear_ed25519_host_key" bash "$tmp/integration/durcir-rootfs.sh" "$tmp/src/out/telstra-owrt612-22-PRIVATE.img" "$tmp/racine-A.img"
echo UW:boot-A
STOCK_TEXT_OFFSET=1 python3 kernel/make-boot.py --raw "$tmp/p39.img" "$k/Image" "$k/mt6890-meteor2.dtb" "$sdk" "$tmp/boot-A.img"
cd "$tmp"
sha256sum boot-A.img > boot-A.img.sha256
for f in boot-A.img boot-A.img.sha256 racine-A.img racine-A.img.sha256 hote-a.known_hosts dropbear_ed25519_host_key; do
 test ! -e "$dest/$f"
 cp "$f" "$dest/$f"
done
