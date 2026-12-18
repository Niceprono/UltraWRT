#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Never mount a developer's upstream checkout, kernel output, or device files.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
case "$#:${1:-}" in
    2:check|2:probe|3:kernel) ;;
    *) echo "Usage: bash tools/release/build.sh check UPSTREAM | probe UPSTREAM | kernel UPSTREAM NEW_OUTPUT" >&2; exit 2 ;;
esac
upstream=$(realpath "$2")
revision=0138e998ad8baaece079ea65aef85bb8138628c6
linux="linux-6.12.122.tar.xz"
pin=9996dbb27157f37ead16b49d64fef540a5a49e87165aeb129dd088d1dfc18f3a
export GIT_NO_REPLACE_OBJECTS=1
test "$(git -C "$upstream" rev-parse HEAD)" = "$revision"
test "$(git -C "$upstream" rev-parse HEAD:kernel-port)" = 6ba8a958cb02fb6afec99873645d9764de439699
test "$(python3 -Ic 'import json;print(json.load(open("integration/references.json"))["revision"])')" = "$revision"
# Validate the exported commit even if the supplied upstream worktree is dirty.
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/upstream"
git -C "$upstream" archive "$revision" | tar -xf - -C "$work/upstream"
(
    cd "$work"
    python3 -IB "$root/integration/preparer.py" "$work/upstream"
    cd upstream
    patches=("$root/integration/UltraWRT-6.12.122.patch" "$work/interface-fr.patch")
    git apply --check "${patches[@]}"
    git apply "${patches[@]}"
    grep -Fx "V=6.12.122" kernel-port/scripts/pristine.sh
    grep -Fx "PIN=$pin" kernel-port/scripts/pristine.sh
    python3 -IB "$root/integration/tests_radio.py" "$PWD"
    python3 -IB "$root/tests/test_kernel_warnings.py" "$PWD"
)
if [[ "$1" = check ]]; then exit 0; fi

# Only the release path requires an entirely clean, committed, audited tree.
if [[ "$1" = kernel ]]; then
    test -z "$(git status --porcelain --untracked-files=all)" || { echo 'Dirty checkout' >&2; exit 1; }
    node tests/publication.cjs
    out=$(realpath -m "$3")
    [[ "$out/" != "$root/"* ]] && [[ ! -e "$out" && ! -L "$out" ]] || exit 1
fi
commit=$(git rev-parse HEAD)
mkdir "$work/k" "$work/package"
port="$work/upstream/kernel-port"
curl --proto '=https' --proto-redir '=https' --retry 3 -fsSL \
    "https://cdn.kernel.org/pub/linux/kernel/v6.x/$linux" -o "$work/k/$linux"
(cd "$work/k" && printf '%s  %s\n' "$pin" "$linux" | sha256sum --check -)
docker build --platform linux/amd64 --iidfile "$work/builder.id" \
    --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt - < tools/release/Dockerfile
# No remote scripts or package downloads during compilation.
image=$(cat "$work/builder.id")
run=(docker run --rm --network none --platform linux/amd64 --cap-drop ALL --security-opt no-new-privileges)
# Account for UID mapping with rootless Docker. Work tree and output must stay writable.
user=$("${run[@]}" -v "$work/k:/k:ro" "$image" stat -c '%u:%g' /k)
"${run[@]}" --user "$user" \
    -e PROFILE=openwrt -e ARCH=arm64 -e CROSS_COMPILE=aarch64-linux-gnu- -e MODE="$1" -e KBUILD_BUILD_USER=ultrawrt -e KBUILD_BUILD_HOST=builder \
    -e KBUILD_BUILD_VERSION=1 -e KBUILD_BUILD_TIMESTAMP="@$(git show -s --format=%ct "$commit")" \
    -v "$port:/p" -v "$work/k:/k" -v "$root/tests/test_kernel_gro.py:/test.py:ro" -v "$root/tests/test_kernel_gro.c.in:/test_kernel_gro.c.in:ro" \
    -v "$root/tools/release/compile.sh:/compile.sh:ro" "$image" bash /compile.sh
if [[ "$1" = probe ]]; then exit 0; fi
# Keep only named outputs, never .config folders, keys or the Docker worktree.
stage="$work/package"
for name in module-cert.pem Image config mt6890-meteor2.dtb toolchain.tsv modules/{mt76,mt76-connac-lib,mt7915e}.ko; do
    install -m 0644 "$port/out/openwrt/$name" "$stage/"
done
mv "$work/k/$linux" "$stage/"
git archive --format=tar --prefix=UltraWRT/ "$commit" > "$stage/UltraWRT.tar"
git -C "$upstream" archive --format=tar --prefix=dpusta/ "$revision" kernel-port LICENSE > "$stage/port.tar"
python3 -IB tools/release/bundle.py prepare "$stage" "$commit"
mkdir "$out"
cp "$stage"/* "$out/"
echo "Unsigned kernel candidate in $out"
