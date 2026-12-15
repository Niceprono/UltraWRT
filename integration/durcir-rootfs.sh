#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# UltraWRT • Durcissement hors ligne d'une image rootfs_a (256 Mio) produite par dpusta/telstra-5g-modem-2
#
# Usage :
#   ADMIN_PUB=/chemin/prive/admin.pub \
#   SLOTA_HOST_PUB=/chemin/prive/hote-a.known_hosts \
#   ./integration/durcir-rootfs.sh <entree-dpusta.img> <sortie-durcie.img>
#
# Variables d'environnement :
#   ADMIN_PUB        Clé publique Ed25519 autorisée pour root (obligatoire)
#   SLOTA_HOST_PUB   Fichier known_hosts généré sous l'alias ultrawrt-a (obligatoire)
#   SLOTA_HOST_KEY   Clé hôte Dropbear Ed25519 existante à réutiliser, ou chemin où la sauvegarder (optionnel)
#   BUILD_CONTAINER  Conteneur Docker préparé par dpusta (défaut : telstra-build)
#
# Ce script :
# - verrouille le compte root (root:*: dans /etc/shadow) ;
# - limite Dropbear à DirectInterface 'lan', clé Ed25519 uniquement (PasswordAuth/RootPasswordAuth 'off') ;
# - injecte ADMIN_PUB dans /etc/dropbear/authorized_keys (0600) et une clé hôte Ed25519 fixe ;
# - limite uhttpd à 127.0.0.1:80 (accès LuCI par tunnel SSH local uniquement) ;
# - règle la langue LuCI par défaut sur 'fr' ;
# - vérifie l'absence de telnetd/fibo*, les droits lecture seule de telstra-cell et les 3 modules Wi-Fi signés ;
# - reconstruit une image brute de 256 Mio (SquashFS + compteurs TGUARD1 + ext4) + son fichier .sha256.
set -euo pipefail
umask 077

if [ "$#" -ne 2 ]; then
  echo "Usage : ADMIN_PUB=... SLOTA_HOST_PUB=... $0 <entree-dpusta.img> <sortie-durcie.img>" >&2
  exit 2
fi

IN_IMG="$1"
OUT_IMG="$2"
BUILD_CONTAINER="${BUILD_CONTAINER:-telstra-build}"

stop() { echo "ARRÊT : $*" >&2; exit 1; }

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

[ -n "${ADMIN_PUB:-}" ] || stop "variable requise manquante : ADMIN_PUB"
[ -n "${SLOTA_HOST_PUB:-}" ] || stop "variable requise manquante : SLOTA_HOST_PUB"
[ -f "$IN_IMG" ] || stop "image d'entrée absente : $IN_IMG"
[ "$(file_size "$IN_IMG")" = "268435456" ] || stop "l'image d'entrée ne fait pas exactement 256 Mio (268435456 octets)"
[ -r "$ADMIN_PUB" ] || stop "clé publique ADMIN_PUB illisible : $ADMIN_PUB"

ADMIN_LINE="$(awk 'NF>=2 {print; exit}' "$ADMIN_PUB")"
case "$ADMIN_LINE" in
  "ssh-ed25519 "*) ;;
  *) stop "ADMIN_PUB doit contenir une clé publique ssh-ed25519" ;;
esac

command -v docker >/dev/null 2>&1 || stop "docker introuvable (requis pour le conteneur $BUILD_CONTAINER)"
docker start "$BUILD_CONTAINER" >/dev/null || stop "impossible de démarrer le conteneur $BUILD_CONTAINER"

WORK="/b/uw-harden-$$"
cleanup() {
  docker exec "$BUILD_CONTAINER" rm -rf "$WORK" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker exec "$BUILD_CONTAINER" sh -c "rm -rf '$WORK' && mkdir -p '$WORK/in' '$WORK/out'"
docker cp "$IN_IMG" "$BUILD_CONTAINER:$WORK/in/base.img"
docker cp "$ADMIN_PUB" "$BUILD_CONTAINER:$WORK/in/authorized_keys"

REUSE_KEY=0
if [ -n "${SLOTA_HOST_KEY:-}" ] && [ -f "$SLOTA_HOST_KEY" ]; then
  docker cp "$SLOTA_HOST_KEY" "$BUILD_CONTAINER:$WORK/in/dropbear_ed25519_host_key"
  REUSE_KEY=1
fi

docker exec -i -e WORK="$WORK" -e REUSE_KEY="$REUSE_KEY" "$BUILD_CONTAINER" bash -s <<'IN_CONTAINER'
set -euo pipefail
umask 077
R="$WORK/root"

unsquashfs -no-xattrs -d "$R" "$WORK/in/base.img" >/dev/null

# 1. Compte root verrouillé par mot de passe
sed -i 's#^root:[^:]*:#root:*:#' "$R/etc/shadow"

# 2. Dropbear sur br-lan uniquement, par clé Ed25519, avec clé hôte fixe
mkdir -p "$R/etc/dropbear"
chmod 700 "$R/etc/dropbear"
install -m 600 -o 0 -g 0 "$WORK/in/authorized_keys" "$R/etc/dropbear/authorized_keys"

if [ "$REUSE_KEY" = "1" ]; then
  install -m 600 -o 0 -g 0 "$WORK/in/dropbear_ed25519_host_key" "$R/etc/dropbear/dropbear_ed25519_host_key"
else
  rm -f "$R/etc/dropbear/dropbear_ed25519_host_key"
  if command -v dropbearkey >/dev/null 2>&1; then
    dropbearkey -t ed25519 -f "$R/etc/dropbear/dropbear_ed25519_host_key" >/dev/null
  else
    chroot "$R" /usr/bin/dropbearkey -t ed25519 -f /etc/dropbear/dropbear_ed25519_host_key >/dev/null
  fi
  chmod 600 "$R/etc/dropbear/dropbear_ed25519_host_key"
  chown 0:0 "$R/etc/dropbear/dropbear_ed25519_host_key"
fi

if command -v dropbearkey >/dev/null 2>&1; then
  PUB_LINE="$(dropbearkey -y -f "$R/etc/dropbear/dropbear_ed25519_host_key" | awk '/^ssh-ed25519 /{print $1, $2; exit}')"
else
  PUB_LINE="$(chroot "$R" /usr/bin/dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key | awk '/^ssh-ed25519 /{print $1, $2; exit}')"
fi
[ -n "$PUB_LINE" ] || { echo "Impossible d'extraire la clé publique hôte Ed25519" >&2; exit 1; }
printf 'ultrawrt-a %s\n' "$PUB_LINE" > "$WORK/out/slotA.known_hosts"
cp "$R/etc/dropbear/dropbear_ed25519_host_key" "$WORK/out/dropbear_ed25519_host_key"

cat > "$R/etc/config/dropbear" <<'EOF'
config dropbear main
	option enable '1'
	option PasswordAuth 'off'
	option RootPasswordAuth 'off'
	option Port '22'
	option DirectInterface 'lan'
	list keyfile '/etc/dropbear/dropbear_ed25519_host_key'
EOF
chmod 644 "$R/etc/config/dropbear"
chown 0:0 "$R/etc/config/dropbear"

# 3. uhttpd limité à 127.0.0.1:80 (accès par tunnel SSH local uniquement)
python3 -I - "$R/etc/config/uhttpd" <<'PY'
from pathlib import Path
import re, sys

p = Path(sys.argv[1])
lines = p.read_text(encoding='utf-8').splitlines(True)
out = []
inserted = False
for line in lines:
    if re.match(r"^\s*(?:list|option)\s+(?:listen_http|listen_https|redirect_https)\b", line):
        continue
    out.append(line)
    if not inserted and re.match(r"^\s*config\s+uhttpd\b", line):
        out.append("\tlist listen_http '127.0.0.1:80'\n")
        inserted = True
if not inserted:
    raise SystemExit("Section config uhttpd introuvable")
p.write_text("".join(out), encoding='utf-8')
PY
chown 0:0 "$R/etc/config/uhttpd"

# 4. Langue LuCI par défaut en français
python3 -I - "$R/etc/config/luci" <<'PY'
from pathlib import Path
import re, sys

p = Path(sys.argv[1])
txt = p.read_text(encoding='utf-8')
if re.search(r"^\s*option\s+lang\s+", txt, re.M):
    txt = re.sub(r"^(\s*option\s+lang\s+).*$", r"\1'fr'", txt, count=1, flags=re.M)
else:
    txt = re.sub(r"^(\s*config\s+core\s+['\"]?main['\"]?\s*\n)", r"\1\toption lang 'fr'\n", txt, count=1, flags=re.M)
p.write_text(txt, encoding='utf-8')
PY
chown 0:0 "$R/etc/config/luci"

# 5. Contrôles de durcissement avant empaquetage
grep -q '^root:\*:' "$R/etc/shadow" || { echo "Échec contrôle /etc/shadow" >&2; exit 1; }
grep -q "option PasswordAuth 'off'" "$R/etc/config/dropbear" || { echo "Échec contrôle Dropbear PasswordAuth" >&2; exit 1; }
grep -q "option RootPasswordAuth 'off'" "$R/etc/config/dropbear" || { echo "Échec contrôle Dropbear RootPasswordAuth" >&2; exit 1; }
grep -q "option DirectInterface 'lan'" "$R/etc/config/dropbear" || { echo "Échec contrôle Dropbear DirectInterface" >&2; exit 1; }
grep -q "list listen_http '127.0.0.1:80'" "$R/etc/config/uhttpd" || { echo "Échec contrôle uhttpd 127.0.0.1:80" >&2; exit 1; }
! grep -Eq "listen_http.*(0\.0\.0\.0|\[::\])|listen_https" "$R/etc/config/uhttpd" || { echo "Échec contrôle uhttpd écoute externe" >&2; exit 1; }
grep -q "option lang 'fr'" "$R/etc/config/luci" || { echo "Échec contrôle langue LuCI" >&2; exit 1; }
[ ! -e "$R/etc/config/wireless" ] || { echo "Échec contrôle : /etc/config/wireless présent" >&2; exit 1; }
[ -z "$(find "$R" -name 'telnetd*' -o -name 'fibo*' | head -1)" ] || { echo "Échec contrôle : telnetd ou fibo* présent" >&2; exit 1; }
[ "$(find "$R/lib/modules" -name '*.ko' | wc -l)" = "3" ] || { echo "Échec contrôle : 3 modules Wi-Fi attendus" >&2; exit 1; }
for ko in "$R"/lib/modules/*/*.ko; do
  tail -c 28 "$ko" | grep -q "Module signature appended" || { echo "Module non signé : $ko" >&2; exit 1; }
done

python3 -I - "$R/usr/share/rpcd/acl.d/luci-app-telstra-cell.json" <<'PY'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['luci-app-telstra-cell']
if set(d) != {'description', 'read'} or d['read'] != {'ubus': {'telstra-cell': ['status']}}:
    raise SystemExit("ACL telstra-cell non conforme (lecture seule attendue)")
PY

# 6. Empaquetage 256 Mio identique à dpusta (SquashFS + TGUARD1 + ext4)
bash /exp/make-full-image.sh "$R" "$WORK/out/hardened.img"
IN_CONTAINER

mkdir -p "$(dirname "$OUT_IMG")" "$(dirname "$SLOTA_HOST_PUB")"
docker cp "$BUILD_CONTAINER:$WORK/out/hardened.img" "$OUT_IMG"
chmod 600 "$OUT_IMG"
docker cp "$BUILD_CONTAINER:$WORK/out/slotA.known_hosts" "$SLOTA_HOST_PUB"
chmod 600 "$SLOTA_HOST_PUB"

if [ -n "${SLOTA_HOST_KEY:-}" ] && [ "$REUSE_KEY" = "0" ]; then
  mkdir -p "$(dirname "$SLOTA_HOST_KEY")"
  docker cp "$BUILD_CONTAINER:$WORK/out/dropbear_ed25519_host_key" "$SLOTA_HOST_KEY"
  chmod 600 "$SLOTA_HOST_KEY"
fi

[ "$(file_size "$OUT_IMG")" = "268435456" ] || stop "l'image de sortie ne fait pas exactement 256 Mio"
SHA="$(sha256_file "$OUT_IMG")"
printf '%s  %s\n' "$SHA" "$(basename "$OUT_IMG")" > "$OUT_IMG.sha256"
chmod 600 "$OUT_IMG.sha256"

echo "OK image durcie : $OUT_IMG (256 Mio, SHA-256 $SHA)"
echo "OK clé hôte épinglée : $SLOTA_HOST_PUB"
