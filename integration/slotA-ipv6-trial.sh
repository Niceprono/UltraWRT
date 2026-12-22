#!/bin/bash
# UltraWRT • Outil générique d’essai sur l’emplacement A en IPv6 link-local uniquement
# Cible : Arcadyan AW1000 Ultra (MediaTek MT6890 / telstra,meteor2)
#
# Contrôles prévus :
# - IPv6 link-local uniquement sur l’interface dédiée (IFACE, défaut en0) — ne touche jamais 192.168.1.1
# - StrictHostKeyChecking=yes avec clés hôtes épinglées (SLOTB_HOST_PUB pour B, SLOTA_HOST_PUB pour A)
# - TRIES=1 par défaut (retour attendu sur B après échec, sans garantie)
# - DRYRUN=1 respecté dans CHAQUE commande d’écriture (kernel, prepare, trial, commit, back, kernel-restore)
# - Cibles à vérifier : BusyBox (stock 19.07.7) et OpenWrt 25.12.7 (lecture de contrôle non mise en cache)
# - N’écrit jamais boot_b (p39), rootfs_sig_b (p40), rootfs_b (p41), proinfo, nvdata ou nvram
#
# Variables d’environnement :
#   IFACE           Interface Ethernet isolée (défaut : en0)
#   ROUTER_B_LL     Adresse IPv6 link-local du routeur sur B sans %IFACE (ex. fe80::xxxx:xxxx:xxxx:xxxx)
#   ROUTER_A_LL     Adresse IPv6 link-local sur A sans %IFACE (optionnel : découverte auto sur IFACE)
#   SLOTB_HOST_PUB  Fichier known_hosts épinglant la clé hôte ECDSA de B sous l’alias ultrawrt-en0
#   SLOTA_HOST_PUB  Fichier known_hosts épinglant la clé hôte Ed25519 de A sous l’alias ultrawrt-a
#   ADMIN_KEY       Clé privée Ed25519 d’administration pour A (chiffrée par phrase secrète)
#   BOOT_IMG        Image boot_a signée de 32 Mio (+ fichier .sha256 associé)
#   ROOT_IMG        Image rootfs_a de 256 Mio (+ fichier .sha256 associé)
#   VERIFIER        Script optionnel de contrôle hors ligne de BOOT_IMG avant écriture
#   TRIES           Nombre d’essais pour trial : 1, 2 ou 3 (défaut : 1)
#   DRYRUN          Si non vide, exécute tous les contrôles sans rien écrire sur l’eMMC
#   LOG_ROOT        Dossier où écrire les journaux locaux (défaut : répertoire courant)
#
# Commandes :
#   status | kernel | prepare | trial | verify-a | luci-tunnel | commit | back | kernel-restore
set -euo pipefail
umask 077

STEP=${1:-status}
TRIES=${TRIES:-1}
DRYRUN=${DRYRUN:-}
IFACE=${IFACE:-en0}
LOG_ROOT=${LOG_ROOT:-$PWD}
EXPECTED_KERNEL=${EXPECTED_KERNEL:-6.12.122}
ALLOW_OLD_BOOT_SHA=${ALLOW_OLD_BOOT_SHA:-}

case "$TRIES" in
  1|2|3) ;;
  *) echo "ARRÊT : TRIES doit valoir 1, 2 ou 3 (recommandé : 1)" >&2; exit 1 ;;
esac

mkdir -p "$LOG_ROOT"
LOG_DIR="$(mktemp -d "$LOG_ROOT/slotA-logs-XXXXXXXX")"
CTRL_DIR="$(mktemp -d /tmp/uw-ssh.XXXXXX)"
CTRL_SOCK_B="$CTRL_DIR/ctrl-b"
CTRL_SOCK_A="$CTRL_DIR/ctrl-a"
TARGET_B_ACTIVE=""
TARGET_A_ACTIVE=""
UPLOAD=""

cleanup() {
  if [ -n "$TARGET_B_ACTIVE" ] && [ -S "$CTRL_SOCK_B" ]; then
    if [[ "$UPLOAD" =~ ^/tmp/uw-image[.][a-zA-Z0-9]{8}$ ]]; then
      SB "rm -f '$UPLOAD'" </dev/null >/dev/null 2>&1 || true
    fi
    ssh -F /dev/null -6 -o ControlPath="$CTRL_SOCK_B" -O exit "root@$TARGET_B_ACTIVE" >/dev/null 2>&1 || true
  fi
  if [ -n "$TARGET_A_ACTIVE" ] && [ -S "$CTRL_SOCK_A" ]; then
    ssh -F /dev/null -6 -o ControlPath="$CTRL_SOCK_A" -O exit "root@$TARGET_A_ACTIVE" >/dev/null 2>&1 || true
  fi
  rm -rf "$CTRL_DIR"
}
trap cleanup EXIT

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG_DIR/summary.txt"; }
stop() { say "ARRÊT : $*" >&2; exit 1; }

require_var() {
  local name="$1"
  [ -n "${!name:-}" ] || stop "variable requise manquante : $name"
}

file_size() {
  stat -c %s "$1" 2>/dev/null || stat -f %z "$1"
}

sha256_file() {
  if command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | cut -d' ' -f1
  else
    sha256sum "$1" | cut -d' ' -f1
  fi
}

slot_hex() { printf '%02x%02x%02x%02x' "$1" "$2" "$3" "$4"; }
SLOTS_ORIG="$(slot_hex 14 2 1 1)$(slot_hex 15 2 1 1)"
SLOTS_TRY="$(slot_hex 15 "$TRIES" 0 0)$(slot_hex 14 2 1 1)"
SLOTS_COMMIT="$(slot_hex 15 2 1 1)$(slot_hex 14 2 1 1)"
MISC_ORIG="0041423000000000${SLOTS_ORIG}"
MISC_TRY="0041423000000000${SLOTS_TRY}"
MISC_FALLBACK="0041423000000000000000000f020101"
MISC_COMMIT="0041423000000000${SLOTS_COMMIT}"

[ "${SLOTS_TRY:0:2}" = "0f" ] && [ "${SLOTS_TRY:4:2}" = "00" ] && [ "${SLOTS_TRY:8:8}" = "0e020101" ] \
  || stop "incohérence interne des octets misc : $SLOTS_TRY"

iface_is_active() {
  if [ -r "/sys/class/net/$IFACE/operstate" ]; then
    [ "$(cat "/sys/class/net/$IFACE/operstate")" = "up" ] && return 0
  fi
  if [ -r "/sys/class/net/$IFACE/carrier" ]; then
    [ "$(cat "/sys/class/net/$IFACE/carrier" 2>/dev/null || echo 0)" = "1" ] && return 0
  fi
  if command -v ifconfig >/dev/null 2>&1; then
    ifconfig "$IFACE" 2>/dev/null | grep -q "status: active" && return 0
  fi
  return 1
}

[[ "$IFACE" =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,14}$ ]] || stop "interface invalide"
[[ "$EXPECTED_KERNEL" =~ ^6[.]12[.]([1-9][0-9]{0,4})$ ]] || stop "version 6.12.x attendue"
# Retain access to an older installed A for recovery, never confirm it.
case "$STEP" in
  back|status|kernel-restore|luci-tunnel) ;;
  *) (( BASH_REMATCH[1] >= 119 )) || stop "CVE-2026-139281 : noyau refusé" ;;
esac
iface_is_active || stop "interface inactive"

# Aucun nom DNS, aucune adresse routable ni autre zone réseau. OpenSSH
# interprète aussi les espaces et les % de UserKnownHostsFile.
check_target() {
  local addr="${1%\%*}"
  [ "$1" = "$addr%$IFACE" ] || stop "interface SSH inattendue"
  python3 -I - "$addr" <<'PY' || stop "IPv6 link-local requise"
from ipaddress import IPv6Address
import sys
try:
    address = sys.argv[1]
    if '%' in address or not IPv6Address(address).is_link_local:
        raise SystemExit(1)
except ValueError:
    raise SystemExit(1)
PY
}

check_pin() {
  local pin="$1"
  [[ "$pin" =~ ^/[a-zA-Z0-9_./-]+$ ]] && [ -f "$pin" ] || stop "chemin known_hosts non sûr"
  LC_ALL=C awk -v alias="$2" -v kind="$3" '
    NF && (++n != 1 || NF != 3 || $1 != alias || $2 != kind) {exit 1}
    END {if (n != 1) exit 1}
  ' "$pin" || stop "entrée known_hosts invalide"
  ssh-keygen -lf "$pin" >/dev/null 2>&1 || stop "clé hôte illisible"
}

open_slot_b_session() {
  require_var ROUTER_B_LL
  require_var SLOTB_HOST_PUB
  check_pin "$SLOTB_HOST_PUB" ultrawrt-en0 ecdsa-sha2-nistp256
  TARGET_B_ACTIVE="${ROUTER_B_LL}%${IFACE}"
  check_target "$TARGET_B_ACTIVE"
  say "Connexion à B en IPv6 link-local (clé ECDSA épinglée)..."
  ssh -F /dev/null -6 \
    -o HostKeyAlias=ultrawrt-en0 \
    -o HostKeyAlgorithms=ecdsa-sha2-nistp256 \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTB_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
    -o PubkeyAuthentication=no \
    -o KbdInteractiveAuthentication=no \
    -o PreferredAuthentications=password \
    -o ForwardAgent=no \
    -o ForwardX11=no \
    -o ConnectTimeout=10 \
    -o ServerAliveInterval=15 \
    -o ControlMaster=yes \
    -o ControlPath="$CTRL_SOCK_B" \
    -o ControlPersist=300 \
    -fN "root@$TARGET_B_ACTIVE" || stop "échec SSH vers B"
}

SB() {
  ssh -F /dev/null -6 \
    -o HostKeyAlias=ultrawrt-en0 \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTB_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
    -o PreferredAuthentications=none \
    -o ControlMaster=no \
    -o ControlPath="$CTRL_SOCK_B" \
    -o BatchMode=yes \
    -o ConnectTimeout=10 \
    "root@$TARGET_B_ACTIVE" "$@"
}

discover_slot_a_ll() {
  if [ -n "${ROUTER_A_LL:-}" ]; then
    echo "${ROUTER_A_LL}%${IFACE}"
    return 0
  fi
  local found=""
  if command -v ndp >/dev/null 2>&1; then
    ping6 -c 2 -i 0.2 "ff02::1%${IFACE}" >/dev/null 2>&1 || true
    found=$(ndp -an | awk -v i="$IFACE" '$3==i && $1 ~ /^fe80::/ && $4!="permanent" && $2!="(incomplete)" {print $1; exit}')
  elif command -v ip >/dev/null 2>&1; then
    ping -6 -c 2 -I "$IFACE" ff02::1 >/dev/null 2>&1 || true
    found=$(ip -6 neigh show dev "$IFACE" | awk '$1 ~ /^fe80::/ && $NF!="FAILED" && $NF!="INCOMPLETE" {print $1; exit}')
    [ -n "$found" ] && found="${found}%${IFACE}"
  fi
  if [ -n "$found" ]; then
    echo "$found"
  elif [ -n "${ROUTER_B_LL:-}" ]; then
    echo "${ROUTER_B_LL}%${IFACE}"
  else
    stop "impossible de découvrir l’adresse IPv6 link-local sur $IFACE (définir ROUTER_A_LL)"
  fi
}

open_slot_a_session() {
  require_var ADMIN_KEY
  require_var SLOTA_HOST_PUB
  [ -r "$ADMIN_KEY" ] || stop "clé d’administration Ed25519 illisible"
  check_pin "$SLOTA_HOST_PUB" ultrawrt-a ssh-ed25519
  local target="$1"
  TARGET_A_ACTIVE="$target"
  check_target "$target"
  say "Connexion à A en IPv6 link-local (clé Ed25519 épinglée)..."
  ssh -F /dev/null -6 \
    -i "$ADMIN_KEY" \
    -o IdentitiesOnly=yes \
    -o PreferredAuthentications=publickey \
    -o HostKeyAlias=ultrawrt-a \
    -o HostKeyAlgorithms=ssh-ed25519 \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTA_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
    -o ForwardAgent=no \
    -o ForwardX11=no \
    -o ConnectTimeout=10 \
    -o ServerAliveInterval=15 \
    -o ControlMaster=yes \
    -o ControlPath="$CTRL_SOCK_A" \
    -o ControlPersist=300 \
    -fN "root@$target" || stop "échec SSH vers A"
}

SA() {
  local target="$1"; shift
  ssh -F /dev/null -6 \
    -o HostKeyAlias=ultrawrt-a \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTA_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
    -o PreferredAuthentications=none \
    -o ControlMaster=no \
    -o ControlPath="$CTRL_SOCK_A" \
    -o BatchMode=yes \
    -o ConnectTimeout=10 \
    "root@$target" "$@"
}

BOOT_SHA=""
ROOT_SHA=""

verify_local_boot() {
  require_var BOOT_IMG
  [ -f "$BOOT_IMG" ] || stop "image boot_a absente : $BOOT_IMG"
  [ "$(file_size "$BOOT_IMG")" = "33554432" ] || stop "boot_a ne fait pas exactement 32 Mio"
  [ -r "$BOOT_IMG.sha256" ] || stop "fichier $BOOT_IMG.sha256 manquant"
  BOOT_SHA="$(awk '{print $1; exit}' "$BOOT_IMG.sha256")"
  [[ "$BOOT_SHA" =~ ^[0-9a-f]{64}$ ]] || stop "empreinte invalide dans $BOOT_IMG.sha256"
  local got
  got="$(sha256_file "$BOOT_IMG")"
  [ "$got" = "$BOOT_SHA" ] || stop "SHA-256 de boot_a différent ($got != $BOOT_SHA)"
  if [ -n "${VERIFIER:-}" ]; then
    local py
    py="$(command -v python3 || echo /usr/bin/python3)"
    "$py" -I "$VERIFIER" "$BOOT_IMG" >/dev/null || stop "contrôleur hors ligne refusé pour $BOOT_IMG"
  fi
  say "Image boot_a vérifiée localement (32 Mio, SHA-256 $BOOT_SHA)"
}

verify_local_rootfs() {
  require_var ROOT_IMG
  [ -f "$ROOT_IMG" ] || stop "image rootfs_a absente : $ROOT_IMG"
  [ "$(file_size "$ROOT_IMG")" = "268435456" ] || stop "rootfs_a ne fait pas exactement 256 Mio"
  [ -r "$ROOT_IMG.sha256" ] || stop "fichier $ROOT_IMG.sha256 manquant"
  ROOT_SHA="$(awk '{print $1; exit}' "$ROOT_IMG.sha256")"
  [[ "$ROOT_SHA" =~ ^[0-9a-f]{64}$ ]] || stop "empreinte invalide dans $ROOT_IMG.sha256"
  local got
  got="$(sha256_file "$ROOT_IMG")"
  [ "$got" = "$ROOT_SHA" ] || stop "SHA-256 de rootfs_a différent ($got != $ROOT_SHA)"
  say "Image rootfs_a vérifiée localement (256 Mio, SHA-256 $ROOT_SHA)"
}

remote_misc() {
  "$1" 'dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e "1/1 \"%02x\""' </dev/null
}

SA_WRAP() { SA "$TARGET_A" "$@"; }

# Compare device numbers, not just labels. An alias to B must never be a write target.
check_storage() {
  local fn="$1" root="$2" guard
  guard=$(cat <<'LAYOUT'
set -e
# Sector offsets from dpusta ed72a6f. For p27/p40 only number, name and
# size are pinned. Even unrelated partitions must not overlap a protected range.
awk '
BEGIN {
    spec[1]="misc:64:1024"
    spec[26]="boot_a:552000:65536"; spec[28]="rootfs_a:618560:524288"
    spec[39]="boot_b:1345600:65536"; spec[41]="rootfs_b:1412160:524288"
    spec[27]="rootfs_sig_a::1024"; spec[40]="rootfs_sig_b::1024"
    for (p in spec) { split(spec[p],a,":"); names[a[1]]=p }
}
FNR==1 {
    files++
    dir=FILENAME; sub(/uevent$/,"",dir)
    p=dir; sub(/^.*mmcblk0p/,"",p); sub(/\/$/,"",p)
    if (p !~ /^[1-9][0-9]*$/ || seen[p]++) bad=1
    if ((getline start < (dir "start")) != 1 || (getline size < (dir "size")) != 1 ||
        start !~ /^[1-9][0-9]*$/ || size !~ /^[1-9][0-9]*$/) bad=1
    close(dir "start"); close(dir "size")
    for (i in spec) {
        split(spec[i],a,":")
        if (i==p) {
            if ((a[2]!="" && a[2]!=start) || a[3]!=size) bad=1
        } else if (a[2]!="" && start+0<a[2]+a[3] && start+size>a[2]+0) bad=1
    }
}
/^PARTNAME=/ {
    name=substr($0,10)
    if ((name in names || p in spec) && (!(name in names) || names[name]!=p || found[p]++)) bad=1
}
END {
    for (p in spec) if (!(p in found)) bad=1
    if (bad || files!=ARGC-1) exit 1
}' /sys/class/block/mmcblk0p*/uevent
for p in 1 26 27 28 39 40 41; do
  d=/sys/class/block/mmcblk0p$p
  dev=/dev/mmcblk0p$p
  test -b "$dev"
  if command -v stat >/dev/null 2>&1 && numbers=$(stat -Lc '%t %T' "$dev" 2>/dev/null); then
    set -- $numbers
    test "$#" = 2
    num=$(printf '%d:%d' "0x$1" "0x$2")
  else
    num=$(LC_ALL=C ls -lnL "$dev" | awk '
      NR==1 && $1~/^b/ && $2~/^[0-9]+$/ && $3~/^[0-9]+$/ && $4~/^[0-9]+$/ {
        id=$5
        if (id~/^[0-9]+,$/ && $6~/^[0-9]+$/) id=id $6
        if (id~/^[0-9]+,[0-9]+$/) { sub(/,/,":",id); print id; ok=1 }
      }
      END {exit !(ok && NR==1)}')
  fi
  test -n "$num" && test "$num" = "$(cat "$d/dev")" || exit 1
done
rom=$(cat /sys/class/block/mmcblk0p$expected/dev)
test -n "$rom"
awk -v id="$rom" '
  $5=="/rom" {n++; if ($3==id && $6~/^ro(,|$)/ && / - squashfs /) valid++}
  $5=="/tmp" {t++; if (/ - tmpfs /) ram++}
  END {exit !(valid==1 && n==1 && ram==1 && t==1)}
' /proc/self/mountinfo
if test "$expected" = 41; then
  for part in mmcblk0p26 mmcblk0p28; do
    id=$(cat /sys/class/block/$part/dev)
    awk -v id="$id" '$3==id {exit 1}' /proc/self/mountinfo
    for holder in /sys/class/block/$part/holders/*; do
      test ! -e "$holder"
    done
  done
  for backing in /sys/class/block/loop*/loop/backing_file; do
    test -e "$backing" || continue
    case "$(cat "$backing")" in
      (*/mmcblk0p26|*/mmcblk0p28|*/boot_a|*/rootfs_a) exit 1 ;;
    esac
  done
fi
LAYOUT
)
  "$fn" "expected=$root
$guard" </dev/null || stop "périphériques, /rom, /tmp ou occupation de A non conformes"
}

check_slot() {
  local fn="$1" slot="$2" root="$3" hw release
  hw=$("$fn" 'echo "$(uname -m) $(cat /sys/class/block/mmcblk0/size) $(tr "\0" "\n" < /proc/device-tree/compatible | grep -Ex "telstra,meteor2|mediatek,mt6890" | LC_ALL=C sort | tr "\n" " ")"' </dev/null)
  [[ "$hw" =~ ^aarch64\ ([1-9][0-9]*)\ mediatek,mt6890\ telstra,meteor2\ $ ]] || stop "matériel inattendu"
  say "eMMC · ${BASH_REMATCH[1]} secteurs"
  st=$("$fn" 'tr " " "\n" < /proc/cmdline | grep -E "^(root|bootslot)=" | sort | tr "\n" " "; uname -r' </dev/null)
  release="${st##* }"
  [[ "$st" = "bootslot=$slot root=/dev/mmcblk0p$root $release" && "$release" =~ ^[0-9a-zA-Z_.+-]+$ ]] || stop "emplacement ou racine inattendu"
  if [ "$slot" = a ]; then
    [[ "$release" =~ ^6[.]12[.][0-9]+([-+][a-zA-Z0-9._+-]+)?$ ]] || stop "noyau inattendu"
    [[ "$release" = "$EXPECTED_KERNEL" || "$release" = "$EXPECTED_KERNEL"[-+]* ]] || stop "version différente"
  fi
  say "État courant du routeur : $st"
  check_storage "$fn" "$root"
  m=$(remote_misc "$fn")
  case "$slot:$m" in
    b:"$MISC_ORIG"|b:"$MISC_FALLBACK"|a:"$MISC_COMMIT"|a:00414230000000000f0[0-3]00000e020101) ;;
    *) stop "état misc inattendu" ;;
  esac
  say "Métadonnées misc (0x800) : $m"
}

check_slot_b_preconditions() { check_slot SB b 41; }

check_health_a() {
  SA_WRAP 'test -f /tmp/bootguard.ok && test -f /tmp/telstra/OK &&
    test "$(cat /proc/sys/kernel/tainted)" = 0 &&
    test "$(cat /sys/class/block/mmcblk0p39/ro /sys/class/block/mmcblk0p40/ro /sys/class/block/mmcblk0p41/ro | tr -d "\n")" = 111' </dev/null \
    || stop "contrôles de santé A incomplets, vérifier le démarrage et les protections de B"
  # Ne pas exposer les lignes de processus ou les adresses dans le journal.
  SA_WRAP 'test "$(uci -q get dropbear.main.DirectInterface)" = lan &&
    test "$(uci -q get dropbear.main.PasswordAuth)" = off &&
    test "$(uci -q get dropbear.main.RootPasswordAuth)" = off &&
    test "$(uci -q get uhttpd.main.listen_http)" = 127.0.0.1:80 &&
    test -z "$(uci -q get uhttpd.main.listen_https)" &&
    awk "
      \$4 == \"0A\" {
        if (\$2 == \"0100007F:0050\") local_web++
        else if (\$2 ~ /:(0017|0050|01BB|2800)$/) forbidden++
      }
      END { exit (forbidden || local_web != 1) }
    " /proc/net/tcp /proc/net/tcp6' </dev/null \
    || stop "contrôles SSH, HTTP ou écoutes interdites non conformes"
}

upload_image() {
  local file="$1" expected="$2" got
  UPLOAD=$(SB 'umask 077; mktemp /tmp/uw-image.XXXXXXXX' </dev/null)
  [[ "$UPLOAD" =~ ^/tmp/uw-image[.][a-zA-Z0-9]{8}$ ]] || stop "chemin RAM inattendu"
  gzip -1nc "$file" | SB "cat > '$UPLOAD'"
  got=$(SB "zcat < '$UPLOAD' | sha256sum | cut -c1-64" </dev/null)
  [ "$got" = "$expected" ] || stop "transfert RAM corrompu"
}

set_misc_via_cmd() {
  local fn="$1" slots="$2" expect="$3"
  if [ "$fn" = SB ]; then check_storage SB 41; else check_storage SA_WRAP 28; fi
  [ "$(remote_misc "$fn")" = "$m" ] || return 1
  "$fn" "set -e
    tmp=\$(mktemp /tmp/uw-misc.XXXXXXXX)
    trap 'rm -f \"\$tmp\"; if command -v blockdev >/dev/null; then blockdev --setro /dev/mmcblk0p1 || true; fi' EXIT
    for b in \$(echo $slots | sed 's/../& /g'); do
      if [ \"\$b\" = 00 ]; then
        dd if=/dev/zero bs=1 count=1 2>/dev/null
      else
        printf \"\\\\\$(printf %o 0x\$b)\"
      fi
    done > \"\$tmp\"
    [ \"\$(hexdump -v -e '1/1 \"%02x\"' \"\$tmp\")\" = $slots ] && [ \"\$(wc -c < \"\$tmp\")\" = 8 ] || exit 2
    (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p1 || true)
    [ \"\$(cat /sys/class/block/mmcblk0p1/ro)\" = 0 ] || exit 3
    dd if=\"\$tmp\" of=/dev/mmcblk0p1 bs=1 seek=2056 count=8 conv=notrunc,fsync 2>/dev/null
    sync
    (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p1 || true)
    " </dev/null || return 1
  local got
  got=$(remote_misc "$fn") || return 1
  [ "$got" = "$expect" ]
}

case "$STEP" in
  status)
    open_slot_b_session
    check_slot_b_preconditions
    SB 'for p in 26 27 39 40 41; do printf "p%s=%s\n" "$p" "$(sha256sum /dev/mmcblk0p$p | cut -d" " -f1)"; done' </dev/null | tee "$LOG_DIR/status-b.txt"
    say "OK état lecture seule enregistré dans $LOG_DIR/status-b.txt"
    ;;

  kernel)
    verify_local_boot
    open_slot_b_session
    check_slot_b_preconditions
    cur=$(SB 'echo "$(dd if=/dev/mmcblk0p26 bs=1M 2>/dev/null | sha256sum | cut -c1-64) $(dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64) $(dd if=/dev/mmcblk0p40 bs=512K 2>/dev/null | sha256sum | cut -c1-64)"' </dev/null)
    read -r A0 B0 SB0 <<< "$cur"
    [[ "$A0" =~ ^[a-f0-9]{64}$ && "$B0" =~ ^[a-f0-9]{64}$ && "$SB0" =~ ^[a-f0-9]{64}$ ]] || stop "lecture de contrôle invalide"
    [ "$A0" = "$B0" ] || [ "$A0" = "$BOOT_SHA" ] || { [ -n "$ALLOW_OLD_BOOT_SHA" ] && [ "$A0" = "$ALLOW_OLD_BOOT_SHA" ]; } || stop "contenu inattendu dans boot_a ($A0)"
    upload_image "$BOOT_IMG" "$BOOT_SHA"
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : contrôles et transfert RAM OK, aucune écriture sur eMMC"
      exit 0
    fi
    check_storage SB 41
    res=$(SB "OF=''; IF=''
      dd if=/dev/zero of=/dev/null bs=4096 count=1 oflag=direct 2>/dev/null && { OF=oflag=direct; IF=iflag=direct; }
      (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p26 || true)
      [ \"\$(cat /sys/class/block/mmcblk0p26/ro)\" = 0 ] || exit 3
      zcat < '$UPLOAD' | dd of=/dev/mmcblk0p26 bs=1M \$OF conv=fsync 2>/dev/null
      sync
      [ -z \"\$IF\" ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
      r=\$(dd if=/dev/mmcblk0p26 bs=1M \$IF 2>/dev/null | sha256sum | cut -c1-64)
      (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p26 || true)
      echo \"\$r\"" </dev/null)
    [ "$res" = "$BOOT_SHA" ] || stop "relecture boot_a invalide ($res) — arrêter la procédure, vérifier les sauvegardes"
    after_b=$(SB 'echo "$(dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64) $(dd if=/dev/mmcblk0p40 bs=512K 2>/dev/null | sha256sum | cut -c1-64)"' </dev/null)
    [ "$after_b" = "$B0 $SB0" ] || stop "MODIFICATION INATTENDUE SUR B — NE PAS REDÉMARRER"
    say "OK boot_a (p26) écrit et vérifié ; boot_b et rootfs_sig_b inchangés"
    ;;

  prepare)
    verify_local_rootfs
    open_slot_b_session
    check_slot_b_preconditions
    B0=$(SB 'dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [[ "$B0" =~ ^[a-f0-9]{64}$ ]] || stop "lecture de contrôle invalide"
    upload_image "$ROOT_IMG" "$ROOT_SHA"
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : contrôles et transfert RAM OK, aucune écriture sur eMMC"
      exit 0
    fi
    check_storage SB 41
    res=$(SB "OF=''; IF=''
      dd if=/dev/zero of=/dev/null bs=4096 count=1 oflag=direct 2>/dev/null && { OF=oflag=direct; IF=iflag=direct; }
      (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p28 || true)
      [ \"\$(cat /sys/class/block/mmcblk0p28/ro)\" = 0 ] || exit 3
      zcat < '$UPLOAD' | dd of=/dev/mmcblk0p28 bs=1M \$OF conv=fsync 2>/dev/null
      sync
      [ -z \"\$IF\" ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
      r=\$(dd if=/dev/mmcblk0p28 bs=1M count=256 \$IF 2>/dev/null | sha256sum | cut -c1-64)
      (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p28 || true)
      echo \"\$r\"" </dev/null)
    [ "$res" = "$ROOT_SHA" ] || stop "relecture rootfs_a invalide ($res)"
    B1=$(SB 'dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [ "$B1" = "$B0" ] || stop "MODIFICATION INATTENDUE DE boot_b — NE PAS REDÉMARRER"
    say "OK rootfs_a (p28) écrit et vérifié ; boot_b inchangé"
    ;;

  trial)
    verify_local_boot
    verify_local_rootfs
    open_slot_b_session
    check_slot_b_preconditions
    got_boot=$(SB 'dd if=/dev/mmcblk0p26 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [ "$got_boot" = "$BOOT_SHA" ] || stop "boot_a ne correspond pas à BOOT_IMG"
    got_root=$(SB 'dd if=/dev/mmcblk0p28 bs=1M count=256 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [ "$got_root" = "$ROOT_SHA" ] || stop "rootfs_a ne correspond pas à ROOT_IMG"
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : boot_a, rootfs_a et misc vérifiés. Écrirait $MISC_TRY (TRIES=$TRIES). Aucune écriture."
      exit 0
    fi
    set_misc_via_cmd SB "$SLOTS_TRY" "$MISC_TRY" || stop "ÉCHEC VÉRIFICATION MISC — NE PAS REDÉMARRER"
    say "misc réglé pour un essai unique de A (TRIES=$TRIES, success=0) : $MISC_TRY"
    say "Redémarrage sur A. Ne pas couper l’alimentation. Attendre ~90-120 s puis lancer verify-a (sur un port LAN Gigabit)."
    SB 'sync; (sleep 1; reboot) >/dev/null 2>&1 </dev/null &' </dev/null || true
    ;;

  verify-a)
    TARGET_A="$(discover_slot_a_ll)"
    open_slot_a_session "$TARGET_A"
    check_slot SA_WRAP a 28
    check_health_a
    # Pas de sortie AT brute, de ligne de commande, de MAC ou d’adresse IP dans les journaux.
    SA_WRAP '
      printf "Radio Wi-Fi (nombre) : "; iw list | grep -c "^Wiphy"
      printf "Zones thermiques (nombre) : "; ls -d /sys/class/thermal/thermal_zone* | wc -l
      if telstra-at AT+CGMR 2>/dev/null | grep -q OK; then echo "Modem : OK"; else echo "Modem : non confirmé"; exit 1; fi
    ' </dev/null | tee "$LOG_DIR/verify-slotA.txt"
    say "OK vérification Slot A enregistrée dans $LOG_DIR/verify-slotA.txt"
    ;;

  luci-tunnel)
    require_var ADMIN_KEY
    require_var SLOTA_HOST_PUB
    TARGET_A="$(discover_slot_a_ll)"
    check_target "$TARGET_A"
    check_pin "$SLOTA_HOST_PUB" ultrawrt-a ssh-ed25519
    say "Ouverture du tunnel LuCI http://127.0.0.1:8080 -> A (127.0.0.1:80) (Ctrl-C pour fermer)..."
    # Ne pas passer -6 : l’hôte IPv6 link-local se connecte en IPv6 tout en écoutant sur 127.0.0.1:8080
    ssh -F /dev/null \
      -i "$ADMIN_KEY" \
      -o IdentitiesOnly=yes \
      -o PreferredAuthentications=publickey \
      -o HostKeyAlias=ultrawrt-a \
      -o HostKeyAlgorithms=ssh-ed25519 \
      -o StrictHostKeyChecking=yes \
      -o UserKnownHostsFile="$SLOTA_HOST_PUB" \
      -o GlobalKnownHostsFile=/dev/null \
      -o ForwardAgent=no \
      -o ForwardX11=no \
      -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=15 \
      -N -L 127.0.0.1:8080:127.0.0.1:80 \
      "root@$TARGET_A"
    ;;

  commit)
    TARGET_A="$(discover_slot_a_ll)"
    open_slot_a_session "$TARGET_A"
    check_slot SA_WRAP a 28
    check_health_a
    [ "$m" != "$MISC_COMMIT" ] || stop "A déjà engagé"
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : A sain ($st, misc=$m). Écrirait $MISC_COMMIT. Aucune écriture."
      exit 0
    fi
    set_misc_via_cmd SA_WRAP "$SLOTS_COMMIT" "$MISC_COMMIT" || stop "échec vérification commit misc — NE PAS REDÉMARRER"
    say "OK emplacement A engagé ($MISC_COMMIT : A=15/2/1, B=14/2/1 en secours)"
    ;;

  back)
    TARGET_A="$(discover_slot_a_ll)"
    open_slot_a_session "$TARGET_A"
    check_slot SA_WRAP a 28
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : restaurerait $MISC_ORIG et redémarrerait sur B. Aucune écriture."
      exit 0
    fi
    set_misc_via_cmd SA_WRAP "$SLOTS_ORIG" "$MISC_ORIG" || stop "échec restauration misc — NE PAS REDÉMARRER"
    say "misc restauré ($MISC_ORIG) ; redémarrage sur l’emplacement B..."
    SA_WRAP 'sync; (sleep 1; reboot) >/dev/null 2>&1 </dev/null &' </dev/null || true
    ;;

  kernel-restore)
    open_slot_b_session
    check_slot_b_preconditions
    B0=$(SB 'dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [[ "$B0" =~ ^[a-f0-9]{64}$ ]] || stop "lecture de contrôle invalide"
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : recopierait boot_b ($B0) dans boot_a (p26). Aucune écriture."
      exit 0
    fi
    check_storage SB 41
    res=$(SB "IF=''
      dd if=/dev/zero of=/dev/null bs=4096 count=1 iflag=direct 2>/dev/null && IF=iflag=direct
      (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p26 || true)
      dd if=/dev/mmcblk0p39 of=/dev/mmcblk0p26 bs=1M conv=fsync 2>/dev/null
      sync
      [ -z \"\$IF\" ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
      r=\$(dd if=/dev/mmcblk0p26 bs=1M \$IF 2>/dev/null | sha256sum | cut -c1-64)
      (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p26 || true)
      echo \"\$r\"" </dev/null)
    [ "$res" = "$B0" ] || stop "relecture boot_a restauré invalide ($res != $B0)"
    say "OK boot_a restauré octet pour octet depuis boot_b"
    ;;

  *)
    echo "Commande inconnue : $STEP (status | kernel | prepare | trial | verify-a | luci-tunnel | commit | back | kernel-restore)" >&2
    exit 2
    ;;
esac
