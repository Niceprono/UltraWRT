#!/bin/bash
# UltraWRT • Outil générique d’essai sur l’emplacement A en IPv6 link-local uniquement
# Cible : Arcadyan AW1000 Ultra (MediaTek MT6890 / telstra,meteor2)
#
# Garanties :
# - IPv6 link-local uniquement sur l’interface dédiée (IFACE, défaut en0) — ne touche jamais 192.168.1.1
# - StrictHostKeyChecking=yes avec clés hôtes épinglées (SLOTB_HOST_PUB pour B, SLOTA_HOST_PUB pour A)
# - TRIES=1 par défaut (un échec de démarrage ou un redémarrage revient automatiquement sur B)
# - DRYRUN=1 respecté dans CHAQUE commande d’écriture (kernel, prepare, trial, commit, back, kernel-restore)
# - Compatible BusyBox (stock 19.07.7) et OpenWrt 25.12.6 (lecture de contrôle non mise en cache)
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
#   EXPECTED_MMC_SECTORS Nombre de secteurs attendu sur mmcblk0 (défaut : 30547968)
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
EXPECTED_KERNEL=${EXPECTED_KERNEL:-6.12.}
EXPECTED_MMC_SECTORS=${EXPECTED_MMC_SECTORS:-30547968}
ALLOW_OLD_BOOT_SHA=${ALLOW_OLD_BOOT_SHA:-}

case "$TRIES" in
  1|2|3) ;;
  *) echo "ARRÊT : TRIES doit valoir 1, 2 ou 3 (recommandé : 1)" >&2; exit 1 ;;
esac

LOG_DIR="$LOG_ROOT/slotA-logs-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$LOG_DIR"
CTRL_DIR="$(mktemp -d /tmp/uw-ssh.XXXXXX)"
CTRL_SOCK_B="$CTRL_DIR/ctrl-b"
CTRL_SOCK_A="$CTRL_DIR/ctrl-a"
TARGET_B_ACTIVE=""
TARGET_A_ACTIVE=""

cleanup() {
  if [ -n "$TARGET_B_ACTIVE" ] && [ -S "$CTRL_SOCK_B" ]; then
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

iface_is_active || stop "interface $IFACE inactive"

open_slot_b_session() {
  require_var ROUTER_B_LL
  require_var SLOTB_HOST_PUB
  [ -r "$SLOTB_HOST_PUB" ] || stop "clé hôte B illisible : $SLOTB_HOST_PUB"
  TARGET_B_ACTIVE="${ROUTER_B_LL}%${IFACE}"
  say "Connexion à B en IPv6 link-local : root@$TARGET_B_ACTIVE (clé ECDSA épinglée)..."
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
    -fN "root@$TARGET_B_ACTIVE" || stop "échec SSH vers B ($TARGET_B_ACTIVE)"
}

SB() {
  ssh -F /dev/null -6 \
    -o HostKeyAlias=ultrawrt-en0 \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTB_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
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
  [ -r "$ADMIN_KEY" ] || stop "clé d’administration Ed25519 illisible : $ADMIN_KEY"
  [ -r "$SLOTA_HOST_PUB" ] || stop "clé hôte A illisible : $SLOTA_HOST_PUB"
  local target="$1"
  TARGET_A_ACTIVE="$target"
  say "Connexion à A en IPv6 link-local : root@$target (clé Ed25519 épinglée)..."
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
    -fN "root@$target" || stop "échec SSH vers A ($target)"
}

SA() {
  local target="$1"; shift
  ssh -F /dev/null -6 \
    -o HostKeyAlias=ultrawrt-a \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$SLOTA_HOST_PUB" \
    -o GlobalKnownHostsFile=/dev/null \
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
  [ "${#BOOT_SHA}" = "64" ] || stop "empreinte invalide dans $BOOT_IMG.sha256"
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
  [ "${#ROOT_SHA}" = "64" ] || stop "empreinte invalide dans $ROOT_IMG.sha256"
  local got
  got="$(sha256_file "$ROOT_IMG")"
  [ "$got" = "$ROOT_SHA" ] || stop "SHA-256 de rootfs_a différent ($got != $ROOT_SHA)"
  say "Image rootfs_a vérifiée localement (256 Mio, SHA-256 $ROOT_SHA)"
}

remote_state_b() {
  SB 'tr " " "\n" < /proc/cmdline | grep -E "^(root|bootslot)=" | sort | tr "\n" " "; uname -r' </dev/null
}

remote_misc_b() {
  SB 'dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e "1/1 \"%02x\""' </dev/null
}

check_slot_b_preconditions() {
  local hw st pre m
  hw=$(SB 'echo "$(uname -m) $(cat /sys/class/block/mmcblk0/size) $(tr "\0" "\n" < /proc/device-tree/compatible | grep -x telstra,meteor2)"' </dev/null)
  [ "$hw" = "aarch64 ${EXPECTED_MMC_SECTORS} telstra,meteor2" ] || stop "matériel inattendu : $hw"
  st=$(remote_state_b)
  say "État courant du routeur : $st"
  echo "$st" | grep -q "bootslot=b root=/dev/mmcblk0p41" || stop "le routeur ne tourne pas sur B : $st"
  pre=$(SB 'for p in 1 26 28 39 40 41; do printf "%s:%s " "$(sed -n s/^PARTNAME=//p /sys/class/block/mmcblk0p$p/uevent)" "$(( $(cat /sys/class/block/mmcblk0p$p/size) * 512 ))"; done' </dev/null)
  [ "$pre" = "misc:524288 boot_a:33554432 rootfs_a:268435456 boot_b:33554432 rootfs_sig_b:524288 rootfs_b:268435456 " ] \
    || stop "table de partitions inattendue : $pre"
  m=$(remote_misc_b)
  say "Métadonnées misc (0x800) : $m"
  [ "$m" = "$MISC_ORIG" ] || [ "$m" = "$MISC_FALLBACK" ] || stop "état misc inattendu : $m"
}

set_misc_via_cmd() {
  local fn="$1" slots="$2" expect="$3"
  "$fn" "rm -f /tmp/slot.bin
    for b in \$(echo $slots | sed 's/../& /g'); do
      if [ \"\$b\" = 00 ]; then
        dd if=/dev/zero bs=1 count=1 2>/dev/null
      else
        printf \"\\\\\$(printf %o 0x\$b)\"
      fi
    done > /tmp/slot.bin
    [ \"\$(hexdump -v -e '1/1 \"%02x\"' /tmp/slot.bin)\" = $slots ] && [ \"\$(wc -c < /tmp/slot.bin)\" = 8 ] || exit 2
    (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p1 || true)
    [ \"\$(cat /sys/class/block/mmcblk0p1/ro)\" = 0 ] || exit 3
    dd if=/tmp/slot.bin of=/dev/mmcblk0p1 bs=1 seek=2056 count=8 conv=notrunc,fsync 2>/dev/null
    sync
    (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p1 || true)
    rm -f /tmp/slot.bin" </dev/null
  local got
  got=$("$fn" 'dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e "1/1 \"%02x\""' </dev/null)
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
    [ "$A0" = "$B0" ] || [ "$A0" = "$BOOT_SHA" ] || { [ -n "$ALLOW_OLD_BOOT_SHA" ] && [ "$A0" = "$ALLOW_OLD_BOOT_SHA" ]; } || stop "contenu inattendu dans boot_a ($A0)"
    gzip -9nc "$BOOT_IMG" | SB 'cat > /tmp/boot_a.img.gz'
    up=$(SB 'zcat /tmp/boot_a.img.gz | sha256sum | cut -c1-64' </dev/null)
    [ "$up" = "$BOOT_SHA" ] || { SB 'rm -f /tmp/boot_a.img.gz' </dev/null; stop "transfert boot_a corrompu ($up)"; }
    if [ -n "$DRYRUN" ]; then
      SB 'rm -f /tmp/boot_a.img.gz' </dev/null
      say "DRYRUN=1 : contrôles et transfert RAM OK, aucune écriture sur eMMC"
      exit 0
    fi
    res=$(SB "OF=''; IF=''
      dd if=/dev/zero of=/dev/null bs=4096 count=1 oflag=direct 2>/dev/null && { OF=oflag=direct; IF=iflag=direct; }
      (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p26 || true)
      [ \"\$(cat /sys/class/block/mmcblk0p26/ro)\" = 0 ] || exit 3
      zcat /tmp/boot_a.img.gz | dd of=/dev/mmcblk0p26 bs=1M \$OF conv=fsync 2>/dev/null
      sync
      [ -z \"\$IF\" ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
      r=\$(dd if=/dev/mmcblk0p26 bs=1M \$IF 2>/dev/null | sha256sum | cut -c1-64)
      (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p26 || true)
      rm -f /tmp/boot_a.img.gz
      echo \"\$r\"" </dev/null)
    [ "$res" = "$BOOT_SHA" ] || stop "relecture boot_a invalide ($res) — exécuter kernel-restore"
    after_b=$(SB 'echo "$(dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64) $(dd if=/dev/mmcblk0p40 bs=512K 2>/dev/null | sha256sum | cut -c1-64)"' </dev/null)
    [ "$after_b" = "$B0 $SB0" ] || stop "MODIFICATION INATTENDUE SUR B — NE PAS REDÉMARRER"
    say "OK boot_a (p26) écrit et vérifié ; B et misc intacts"
    ;;

  prepare)
    verify_local_rootfs
    open_slot_b_session
    check_slot_b_preconditions
    B0=$(SB 'dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    gzip -1nc "$ROOT_IMG" | SB 'cat > /tmp/slotA.img.gz'
    up=$(SB 'zcat /tmp/slotA.img.gz | sha256sum | cut -c1-64' </dev/null)
    [ "$up" = "$ROOT_SHA" ] || { SB 'rm -f /tmp/slotA.img.gz' </dev/null; stop "transfert rootfs_a corrompu ($up)"; }
    if [ -n "$DRYRUN" ]; then
      SB 'rm -f /tmp/slotA.img.gz' </dev/null
      say "DRYRUN=1 : contrôles et transfert RAM OK, aucune écriture sur eMMC"
      exit 0
    fi
    res=$(SB "OF=''; IF=''
      dd if=/dev/zero of=/dev/null bs=4096 count=1 oflag=direct 2>/dev/null && { OF=oflag=direct; IF=iflag=direct; }
      (command -v blockdev >/dev/null && blockdev --setrw /dev/mmcblk0p28 || true)
      [ \"\$(cat /sys/class/block/mmcblk0p28/ro)\" = 0 ] || exit 3
      zcat /tmp/slotA.img.gz | dd of=/dev/mmcblk0p28 bs=1M \$OF conv=fsync 2>/dev/null
      sync
      [ -z \"\$IF\" ] && echo 3 > /proc/sys/vm/drop_caches 2>/dev/null || true
      r=\$(dd if=/dev/mmcblk0p28 bs=1M count=256 \$IF 2>/dev/null | sha256sum | cut -c1-64)
      (command -v blockdev >/dev/null && blockdev --setro /dev/mmcblk0p28 || true)
      rm -f /tmp/slotA.img.gz
      echo \"\$r\"" </dev/null)
    [ "$res" = "$ROOT_SHA" ] || stop "relecture rootfs_a invalide ($res)"
    B1=$(SB 'dd if=/dev/mmcblk0p39 bs=1M 2>/dev/null | sha256sum | cut -c1-64' </dev/null)
    [ "$B1" = "$B0" ] || stop "MODIFICATION INATTENDUE DE boot_b — NE PAS REDÉMARRER"
    say "OK rootfs_a (p28) écrit et vérifié ; B et misc intacts"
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
    set_misc_via_cmd SB "$SLOTS_TRY" "$MISC_TRY" || {
      set_misc_via_cmd SB "$SLOTS_ORIG" "$MISC_ORIG" \
        && stop "échec vérification misc ; état initial restauré" \
        || stop "ÉCHEC VÉRIFICATION MISC ($(remote_misc_b)) — NE PAS REDÉMARRER"
    }
    say "misc réglé pour un essai unique de A (TRIES=$TRIES, success=0) : $MISC_TRY"
    say "Redémarrage sur A. Ne pas couper l’alimentation. Attendre ~90-120 s puis lancer verify-a (sur un port LAN Gigabit)."
    SB 'sync; (sleep 1; reboot) >/dev/null 2>&1 </dev/null &' </dev/null || true
    ;;

  verify-a)
    TARGET_A="$(discover_slot_a_ll)"
    open_slot_a_session "$TARGET_A"
    SA "$TARGET_A" '
      echo "=== UNAME ==="; uname -a
      echo "=== CMDLINE ==="; tr " " "\n" < /proc/cmdline | grep -E "^(root|bootslot)="
      echo "=== MISC ==="; dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e "1/1 \"%02x\""; echo
      echo "=== BOOTGUARD ==="; ls -la /tmp/bootguard.ok /tmp/telstra/OK 2>&1 || true
      echo "=== SLOT_B_RO ==="; for p in 39 40 41; do printf "p%s ro=%s\n" "$p" "$(cat /sys/class/block/mmcblk0p$p/ro)"; done
      echo "=== TAINT ==="; cat /proc/sys/kernel/tainted
      echo "=== INTERFACES ==="; ip -br link
      echo "=== WIFI ==="; lsmod | grep mt7 || true; iw list | grep -E "^Wiphy|Band " | head -n 10
      echo "=== THERMALS ==="; for z in /sys/class/thermal/thermal_zone*; do printf "%s: %s\n" "$(cat $z/type 2>/dev/null)" "$(cat $z/temp 2>/dev/null)"; done
      echo "=== MODEM ==="; (telstra-at AT+CGMR AT+CPIN? AT+COPS? 2>&1 || true)
    ' </dev/null | tee "$LOG_DIR/verify-slotA.txt"
    say "OK vérification Slot A enregistrée dans $LOG_DIR/verify-slotA.txt (encore en essai tant que commit n’est pas exécuté)"
    ;;

  luci-tunnel)
    require_var ADMIN_KEY
    require_var SLOTA_HOST_PUB
    TARGET_A="$(discover_slot_a_ll)"
    say "Ouverture du tunnel LuCI http://127.0.0.1:8080 -> A (127.0.0.1:80) via $TARGET_A (Ctrl-C pour fermer)..."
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
    SA_WRAP() { SA "$TARGET_A" "$@"; }
    st=$(SA_WRAP 'tr " " "\n" < /proc/cmdline | grep -E "^(root|bootslot)=" | sort | tr "\n" " "; uname -r' </dev/null)
    echo "$st" | grep -q "bootslot=a root=/dev/mmcblk0p28 ${EXPECTED_KERNEL}" || stop "pas sous Linux ${EXPECTED_KERNEL}* sur A : $st"
    SA_WRAP '[ -f /tmp/bootguard.ok ]' </dev/null || stop "/tmp/bootguard.ok absent (attendre ~90 s après démarrage)"
    m=$(SA_WRAP 'dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e "1/1 \"%02x\""' </dev/null)
    case "$m" in
      00414230000000000f0[0-3]00000e020101) ;;
      *) stop "misc n’est pas un enregistrement d’essai A : $m" ;;
    esac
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
    SA_WRAP() { SA "$TARGET_A" "$@"; }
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
    if [ -n "$DRYRUN" ]; then
      say "DRYRUN=1 : recopierait boot_b ($B0) dans boot_a (p26). Aucune écriture."
      exit 0
    fi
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
