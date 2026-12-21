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
# - refuse une image qui n'est pas OpenWrt 25.12.7 ou dont un paquet sensible est antérieur à sa version corrigée ;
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

# Une seule ligne, sans option authorized_keys. Ne jamais embarquer le
# commentaire pouvant contenir le nom ou le courriel du propriétaire.
ADMIN_LINE="$(LC_ALL=C awk '
  NF {
    if (++n != 1 || $1 != "ssh-ed25519" || length($2) != 68 ||
        $2 !~ /^[a-zA-Z0-9+\/]+$/) exit 1
    print $1, $2
  }
  END { if (n != 1) exit 1 }
' "$ADMIN_PUB")" || stop "ADMIN_PUB doit contenir une seule clé publique ssh-ed25519"

# Les sorties ne doivent écraser ni une sauvegarde ni la clé d'hôte.
for output in "$OUT_IMG" "$OUT_IMG.sha256" "$SLOTA_HOST_PUB"; do
  [ ! -e "$output" ] && [ ! -L "$output" ] || stop "sortie déjà présente, choisir un nouveau chemin"
done
if [ -n "${SLOTA_HOST_KEY:-}" ]; then
  [ ! -L "$SLOTA_HOST_KEY" ] || stop "clé hôte symbolique refusée"
fi

python3 -I - "$OUT_IMG" "$OUT_IMG.sha256" "$SLOTA_HOST_PUB" "${SLOTA_HOST_KEY:-}" <<'PY'
from pathlib import Path
import sys
paths = [Path(p).resolve() for p in sys.argv[1:] if p]
if len(set(paths)) != len(paths):
    raise SystemExit("Chemins de sortie en conflit")
PY

command -v docker >/dev/null 2>&1 || stop "docker introuvable (requis pour le conteneur $BUILD_CONTAINER)"
docker start "$BUILD_CONTAINER" >/dev/null || stop "impossible de démarrer le conteneur $BUILD_CONTAINER"

WORK="$(docker exec "$BUILD_CONTAINER" mktemp -d /b/uw-harden.XXXXXXXX)"
[[ "$WORK" =~ ^/b/uw-harden[.][a-zA-Z0-9]{8}$ ]] || stop "répertoire de travail invalide"
cleanup() {
  docker exec "$BUILD_CONTAINER" rm -rf "$WORK" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker exec "$BUILD_CONTAINER" mkdir "$WORK/in" "$WORK/out"
docker cp "$IN_IMG" "$BUILD_CONTAINER:$WORK/in/base.img"
printf '%s\n' "$ADMIN_LINE" | docker exec -i "$BUILD_CONTAINER" sh -c 'cat > "$1"' sh "$WORK/in/authorized_keys"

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

ssh-keygen -lf "$WORK/in/authorized_keys" | grep -q '(ED25519)$' || { echo "Clé administrateur invalide" >&2; exit 1; }

# Vérifier les fichiers sensibles avant toute modification. L'entrée est une
# image construite localement depuis les sources vérifiées, jamais un dump B.
python3 -I - "$R" <<'POLICY'
from pathlib import Path
import hashlib, json, re, shlex, sys

root = Path(sys.argv[1])

def check(ok, reason):
    if not ok:
        raise SystemExit(reason)

def regular(name):
    path = root / name
    for part in path.relative_to(root).parents:
        check(not (root / part).is_symlink(), "Répertoire symbolique refusé")
    check(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
          "Fichier absent ou lié : " + name)
    return path

for name in ('etc/dropbear', 'etc/rc.d', 'etc/config'):
    check(not (root / name).is_symlink(), "Répertoire symbolique refusé")
for name in ('etc/config/dropbear', 'etc/config/luci', 'etc/shadow', 'etc/passwd'):
    regular(name)
check(not any((root / 'etc/dropbear').glob('*')), "Clé SSH préexistante")
check(not (root / 'etc/rescue').exists(), "Surcharge de secours inattendue")
users = [line.split(':') for line in regular('etc/passwd').read_text().splitlines() if line]
check(all(len(u) == 7 and u[2].isdigit() for u in users)
      and [u[0] for u in users if int(u[2]) == 0] == ['root']
      and [u[1] for u in users if u[0] == 'root'] == ['x'],
      "Compte privilégié inattendu")
shadow = regular('etc/shadow').read_text().splitlines()
check(sum(entry.startswith('root:') for entry in shadow) == 1, "Compte root ambigu")

# Versions minimales corrigées, dont GHSA-788h-w5m4-j5xv pour uhttpd.
release = regular('etc/openwrt_release').read_text().splitlines()
check([l for l in release if l.startswith('DISTRIB_RELEASE')] == ["DISTRIB_RELEASE='25.12.7'"],
      "OpenWrt 25.12.7 attendu")

def version(text):
    # Dates, versions numériques et révision du paquet. Toute autre forme est refusée.
    m = re.fullmatch(r'([0-9]+(?:[.][0-9]+)*)(?:~([0-9a-f]+))?-r([0-9]+)', text)
    check(m, "Version de paquet illisible")
    return tuple(map(int, m[1].split('.'))), int(m[3]), m[2]

installed = {}
for entry in regular('lib/apk/db/installed').read_text(encoding='utf-8', errors='replace').split('\n\n'):
    fields = [line[2:] for key in ('P:', 'V:') for line in entry.splitlines() if line.startswith(key)]
    if not entry.strip():
        continue
    check(len(fields) == 2 and fields[0] not in installed, "Base des paquets incohérente")
    installed[fields[0]] = fields[1]
for name, minimum in {
    'uhttpd': '2026.11.05~93b05e0b-r1',
    'uhttpd-mod-ubus': '2026.11.05~93b05e0b-r1',
    'dropbear': '2026.95-r2',
    'hostapd-common': '2025.08.26-r11',
    'wpad-basic-mbedtls': '2025.08.26-r11',
    'dnsmasq': '2.93-r6',
    'procd': '2026.03.13-r2',
    'odhcpd-ipv6only': '2026.12.14-r1',
}.items():
    check(name in installed, "Paquet absent : " + name)
    found, wanted = version(installed[name]), version(minimum)
    check(found[:2] >= wanted[:2] and (found[0] > wanted[0] or wanted[2] in (None, found[2])),
          f"Paquet trop ancien : {name} {installed[name]}, minimum {minimum}")
    print("OK paquet", name, installed[name])

# Les deux sources proviennent de dpusta@03986f7b, finalize.sh et
# openwrt612/files/etc/uci-defaults/90-telstra-mobile. La zone WAN refuse
# les entrées par défaut, y compris sur WAN mobile, WAN filaire et IPv6.
for name, digest in {
    'etc/config/firewall': '67bf5005d628f698e0050b82ed04dbee089cd6ea463e6572c7b88e8ba145cda4',
    'etc/uci-defaults/90-telstra-mobile': '21cdc9d66065cec727ec8b17b07608af43457533d8938f2751f2cefbc8b426aa'
}.items():
    check(hashlib.sha256(regular(name).read_bytes()).hexdigest() == digest,
          "Pare-feu ou zones réseau différents de la référence")
for name in ('firewall', 'dropbear', 'uhttpd'):
    start = 'S50' if name == 'uhttpd' else 'S19'
    link = root / 'etc/rc.d' / (start + name)
    check(link.is_symlink() and link.resolve() == regular('etc/init.d/' + name),
          "Démarrage du service inattendu : " + name)
for f in root.rglob('*'):
    check(not f.name.lower().startswith(('telnetd','fibo','modem_webapi','wfa_dut','atcid','aqrd','telstra-phy','tailscaled','zerotier'))
          and f.name not in ('authorized_keys', 'authorized_keys2', 'S19telstra-phy', 'wapp'),
          "Service ou clé non autorisé")

def uci(path):
    for raw in path.read_text().splitlines():
        if raw.lstrip().startswith('#'):
            continue
        check(';' not in raw and chr(92) not in raw, "Syntaxe UCI ambiguë")
        row = shlex.split(raw, comments=True)
        if row:
            check((row[0] == 'config' and len(row) in (2, 3))
                  or (row[0] in ('list', 'option') and len(row) == 3), "Entrée UCI inattendue")
            yield row, raw

# Seul le compte système root peut ouvrir une session d’administration.
rpc = [row for row, _ in uci(regular('etc/config/rpcd'))]
check([r[:2] for r in rpc if r[0] == 'config'] == [['config', 'rpcd'], ['config', 'login']]
      and [r for r in rpc if r[1] in ('username','password')] ==
          [['option','username','root'], ['option','password','$p$root']],
      "Configuration de connexion rpcd inattendue")
acl = json.loads(regular('usr/share/rpcd/acl.d/luci-app-telstra-cell.json').read_text())
check(set(acl) == {'luci-app-telstra-cell'}, "Groupe ACL inattendu")
group = acl['luci-app-telstra-cell']
check(set(group) == {'description','read'} and group['read'] == {'ubus': {'telstra-cell':['status']}},
      "ACL cellulaire trop large")
backend = regular('usr/libexec/rpcd/telstra-cell').read_text()
check([line.strip() for line in backend.splitlines() if line.lstrip().startswith('list)')] ==
      ["""list) echo '{ "status": {}, "inbox": {} }'; exit 0 ;;"""], "Méthodes rpcd inattendues")

inbox = json.loads(regular('usr/share/rpcd/acl.d/ultra-inbox.json').read_text())
check(set(inbox) == {'ultrawrt-inbox'}, 'Groupe SMS inattendu')
group = inbox['ultrawrt-inbox']
check(set(group) == {'description','read'} and group['read'] == {'ubus': {'telstra-cell': ['inbox']}},
      'ACL SMS trop large')

trial_acl = json.loads(regular('usr/share/rpcd/acl.d/ultra-radio.json').read_text())
check(set(trial_acl) == {'ultrawrt-radio-trial'}, "Groupe des essais inattendu")
group = trial_acl['ultrawrt-radio-trial']
check(set(group) == {'description', 'write'} and group['write'] == {'ubus': {'ultra-radio': ['trial', 'wifi']}},
      "ACL des essais trop large")
trial_rpc = regular('usr/libexec/rpcd/ultra-radio').read_text()
check([line.strip() for line in trial_rpc.splitlines() if line.lstrip().startswith('list:')] ==
      ["""list:) echo '{"trial":{"proposal":"","window":""},"wifi":{"settings":""}}'; exit 0;;"""], "Méthodes des essais inattendues")

shield = json.loads(regular('usr/share/rpcd/acl.d/ultra-shield.json').read_text())
check(set(shield) == {'ultrawrt-shield-status', 'ultrawrt-shield-control'}, 'Groupes Shield inattendus')
for name, access, method in [('status','read','status'), ('control','write','submit')]:
    group = shield['ultrawrt-shield-' + name]
    check(set(group) == {'description', access} and group[access] == {'ubus': {'ultra-shield': [method]}},
          'ACL DNS trop large')
shield_rpc = regular('usr/libexec/rpcd/ultra-shield').read_text()
check([line.strip() for line in shield_rpc.splitlines() if line.lstrip().startswith('list:')] ==
      ["""list:) echo '{"status":{},"submit":{"action":"","profile":"","allow":"","deny":"","auto":"","history":""}}'; exit 0;;"""],
      'Méthodes Shield inattendues')

slots = json.loads(regular('usr/share/rpcd/acl.d/ultra-slots.json').read_text())
check(set(slots) == {'ultrawrt-slots'}, 'Groupe des emplacements inattendu')
group = slots['ultrawrt-slots']
check(set(group) == {'description','read'} and group['read'] == {'ubus': {'ultra-slots': ['status','fingerprints']}},
      'ACL des emplacements trop large')
slot_rpc = regular('usr/libexec/rpcd/ultra-slots').read_text()
check([line.strip() for line in slot_rpc.splitlines() if line.lstrip().startswith('list:')] ==
      ["""list:) echo '{"status":{},"fingerprints":{}}'; exit 0;;"""], 'Méthodes des emplacements inattendues')

# Retirer les écouteurs existants et imposer une seule instance locale.
web = regular('etc/config/uhttpd')
lines = []
servers = 0
for row, raw in uci(web):
    if row[0] == 'config':
        check(row[1] in ('uhttpd', 'cert'), "Section uhttpd inattendue")
        if row[1] == 'uhttpd':
            servers += 1
            lines.extend(["config uhttpd main", "    list listen_http '127.0.0.1:80'",
                          "    option rfc1918_filter '1'", "    option no_dirlists '1'",
                          "    option no_ubusauth '0'", "    option ubus_cors '0'",
                          # Le tunnel présente toutes les pages depuis 127.0.0.1. La
                          # limite globale max_requests (3) reste active.
                          "    option max_requests_per_source '0'"])
            continue
    elif row[1] in ('listen_http','listen_https','redirect_https','rfc1918_filter',
                    'no_dirlists','no_ubusauth','ubus_cors','max_requests_per_source'):
        continue
    lines.append(raw)
check(servers == 1, "Une seule instance uhttpd attendue")
web.write_text('\n'.join(lines) + '\n')

# Conserver le paquet facultatif et ses règles, sans lancer de service.
if (root / 'etc/config/upnpd').exists():
    cfg = regular('etc/config/upnpd')
    check([r for r, _ in uci(cfg) if r[1] == 'enabled'] == [['option','enabled','0']],
          "UPnP doit être désactivé")
for link in (root / 'etc/rc.d').glob('S[0-9][0-9]miniupnpd'):
    check(link.is_symlink(), "Démarrage UPnP inattendu")
    link.unlink()
POLICY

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
	option LocalPortForward 'on'
	option RemotePortForward 'off'
	option GatewayPorts 'off'
	option mdns 'off'
	list keyfile '/etc/dropbear/dropbear_ed25519_host_key'
EOF
chmod 644 "$R/etc/config/dropbear"
chown 0:0 "$R/etc/config/dropbear"

# 3. uhttpd limité à 127.0.0.1:80 (accès par tunnel SSH local uniquement)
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
grep -q "option max_requests_per_source '0'" "$R/etc/config/uhttpd" || { echo "Échec contrôle uhttpd par adresse" >&2; exit 1; }
grep -q "option lang 'fr'" "$R/etc/config/luci" || { echo "Échec contrôle langue LuCI" >&2; exit 1; }
[ ! -e "$R/etc/config/wireless" ] || { echo "Échec contrôle : /etc/config/wireless présent" >&2; exit 1; }
[ "$(find "$R/lib/modules" -name '*.ko' | wc -l)" = "3" ] || { echo "Échec contrôle : 3 modules Wi-Fi attendus" >&2; exit 1; }
for ko in "$R"/lib/modules/*/*.ko; do
  tail -c 28 "$ko" | grep -q "Module signature appended" || { echo "Module non signé : $ko" >&2; exit 1; }
done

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
