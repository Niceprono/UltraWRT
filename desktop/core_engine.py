# SPDX-License-Identifier: GPL-2.0-only
"""Shared AW1000 Ultra A/B engine for macOS, Linux and Windows desktops."""
import base64
import gzip
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import uuid

from desktop.alpha3 import DEFAULT_KERNEL, MIN_KERNEL, OPENWRT, REBUILD, Refused, parse_kernel, check_private_permissions

import paramiko
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

Mi = 1024**2
STOCK = '9217b24db94b9404496f3ec4a2a18ee7263082835932e54a35d64860e0a41d28'
HEADER = '0041423000000000'
ORIG = HEADER + '0e0201010f020101'
FALL = HEADER + '000000000f020101'
TRIAL = HEADER + '0f0100000e020101'
USED = HEADER + '0f0000000e020101'
ACTIVE = HEADER + '0f0201010e020101'

_HOST = None


def _get(name):
    return _HOST[name] if _HOST is not None and name in _HOST else globals()[name]


class Stop(Exception):
    pass


def check(ok, msg):
    if not ok:
        raise Stop(msg)


def valid_kernel(version):
    try:
        parse_kernel(version)
    except Refused:
        return False
    return True


def fingerprint(key):
    return 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')


def regular(p):
    check(p.is_file() and not p.is_symlink(), 'Fichier ordinaire requis|Regular file required')
    return p


def digest(p):
    _get('regular')(p)
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def meta(p, expected=None):
    raw = _get('regular')(p).read_bytes()
    if expected is not None:
        check(hashlib.sha256(raw).hexdigest() == expected,
              'Manifeste modifié, relancer la simulation|Manifest changed, repeat simulation')
    return json.loads(raw.decode('utf8'))


def save(p, obj):
    with p.open('x', encoding='utf8') as f:
        json.dump(obj, f, indent=2)


def ssh(ip, idx, a=False):
    try:
        addr = ipaddress.IPv6Address(ip.strip().split('%')[0])
    except ValueError:
        raise Stop('Adresse IPv6 incorrecte|Invalid IPv6 address')
    check(addr.is_link_local and int(idx) in [int(i['id']) for i in _get('adapters')()],
          'Vérifiez Ethernet et IPv6 locale.|Check Ethernet and link-local IPv6.')
    s = socket.socket(socket.AF_INET6)
    s.settimeout(10)
    try:
        s.connect((str(addr), 22, 0, int(idx)))
        t = paramiko.Transport(s)
        t.get_security_options().key_types = ('ssh-ed25519',) if a else ('ecdsa-sha2-nistp256',)
        t.start_client(timeout=12)
        t.set_keepalive(20)
        return t
    except Exception:
        s.close()
        raise


class Device:
    def __init__(self, t):
        self.t = t

    def run(self, cmd, f=None, upload=None, *, binary=False):
        with self.t.open_session(timeout=15) as c:
            c.settimeout(360)
            c.set_combine_stderr(False)
            c.exec_command(cmd)
            if upload:
                with upload.open('rb') as src:
                    while b := src.read(131072):
                        c.sendall(b)
            c.shutdown_write()
            data = bytearray()
            limit = _get('Mi')
            while b := c.recv(131072):
                if f:
                    f.write(b)
                else:
                    data.extend(b)
                check(len(data) < limit, 'SSH • réponse trop longue|SSH • response too large')
            check(c.recv_exit_status() == 0,
                  'Commande refusée par le modem. Contrôlez son état.|Device command failed. Check device state.')
            if binary:
                return bytes(data)
            return bytes(data).decode('utf8', 'replace').strip()

    def misc(self):
        return self.run("""dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e '1/1 "%02x"'""")

    def guard(self, a=False):
        hw = self.run(r"""uname -m; cat /sys/class/block/mmcblk0/size; tr '\000' '\n' </proc/device-tree/compatible""").split()
        check(len(hw) >= 4 and hw[0] == 'aarch64' and re.fullmatch(r'[1-9][0-9]*', hw[1])
              and hw[2:].count('telstra,meteor2') == hw[2:].count('mediatek,mt6890') == 1,
              'Modèle incompatible|Unsupported model')
        cmd = self.run('cat /proc/cmdline').split()
        slot = 'bootslot=a' if a else 'bootslot=b'
        root = 'root=/dev/mmcblk0p28' if a else 'root=/dev/mmcblk0p41'
        check(sorted(x for x in cmd if x.startswith(('root=', 'bootslot='))) == [slot, root],
              'Emplacement de démarrage ambigu ou incorrect|Ambiguous or unexpected boot slot')
        # Check partition labels, sector counts, ROM mount and device node identities.
        # Do not trust a /dev alias pointing at the recovery slot.
        lines = self.run(r"""set -e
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
awk -v id="$(cat /sys/class/block/ROOT_NODE/dev)" '
    $5=="/rom" {n++; if($3==id && $6~/^ro(,|$)/ && / - squashfs /) ok++}
    END {if (n==1 && ok==1) print "layout rom"}
' /proc/self/mountinfo""".replace('ROOT_NODE', root.split('/')[-1])).split()
        check(lines == ['layout', 'rom'], 'Partitions ou montage incompatibles|Unexpected partitions or mount')
        state = self.misc()
        check(state in ((TRIAL, USED, ACTIVE) if a else (ORIG, FALL)), 'État A/B inattendu|Unexpected A/B state')
        return state

    def sha(self, n):
        check(re.fullmatch(r'p([1-9]|[1-4][0-9]|5[01])|boot[01]', n), 'Partition incorrecte|Invalid partition')
        return self.run('sha256sum /dev/mmcblk0' + n).split()[0]

    def health(self):
        state = self.guard(True)
        self.run('test -f /tmp/bootguard.ok && test -f /tmp/telstra/OK && test "$(cat /proc/sys/kernel/tainted)" = 0 && test "$(cat /sys/class/block/mmcblk0p39/ro /sys/class/block/mmcblk0p40/ro /sys/class/block/mmcblk0p41/ro | tr -d \'\\n\')" = 111 && test "$(iw list | grep -c "^Wiphy")" -ge 2 && test "$(ls -d /sys/class/thermal/thermal_zone* | wc -l)" -ge 17 && telstra-at AT+CGMR | grep -q OK')
        check(self.run('uname -r').startswith('6.12.'), 'Noyau inattendu|Unexpected kernel')
        # Verify actual TCP listeners, not just boot configuration. No raw endpoints returned.
        ready = self.run(r"""set -f
if [ "$(uci -q get dropbear.@dropbear[0].PasswordAuth)" = off ] &&
    [ "$(uci -q get dropbear.@dropbear[0].RootPasswordAuth)" = off ] &&
    [ "$(uci -q get dropbear.@dropbear[0].DirectInterface)" = lan ] &&
    ubus list telstra-cell | grep -qx telstra-cell &&
    awk '$4=="0A" {
        split($2,a,":")
        if (a[2]=="0050") {if(a[1]=="0100007F") localweb++; else unsafe++}
        if (a[2]=="0017" || a[2]=="2800" || a[2]=="01BB") unsafe++
    } END {exit !(localweb==1 && !unsafe)}' /proc/net/tcp /proc/net/tcp6
then echo ready; fi""")
        check(ready == 'ready', 'Vérifiez LuCI, SSH et les services réseau|Check LuCI, SSH and network services')
        return state


# dpusta 03986f7, ram/ram-switch.sh and openwrt612/files/usr/sbin/telstra-wifi.
# Only checked RAM mirrors on A. No partition access, writes or restore API.
_E2P = (('e2p-2g.bin', '0001'), ('e2p-5g.bin', '0000'))
_E2P_SIZE = 128 * 1024
_E2P_ERROR = 'Calibration MT7915 invalide ou incomplète|Invalid or incomplete MT7915 calibration'
_E2P_PREFLIGHT = r"""set -e
test -f /tmp/telstra/OK
test ! -L /mnt/vendor
test ! -L /mnt/vendor/nvcfg
awk '$2=="/mnt/vendor" && $3=="tmpfs" {ok=1} $2 ~ /^\/mnt\/vendor\/nvcfg(\/|$)/ {bad=1} END{exit (!ok || bad)}' /proc/mounts
for p in 39 40 41; do test "$(cat /sys/class/block/mmcblk0p$p/ro)" = 1; done
for f in /mnt/vendor/nvcfg/e2p-2g /mnt/vendor/nvcfg/e2p-5g; do
    test -f "$f" && test ! -L "$f" || exit 1
    test "$(wc -c < "$f")" = 131072
    sha256sum < "$f"
done"""


def _radio_hashes(d):
    lines = d.run(_E2P_PREFLIGHT).splitlines()
    check(len(lines) == 2 and all(re.fullmatch(r'[a-f0-9]{64}\s+-', line) for line in lines), _E2P_ERROR)
    return [line[:64] for line in lines]


def _calibration_manifest(blobs, host):
    check(isinstance(host, str) and re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', host), _E2P_ERROR)
    files = {}
    for name, domain in _E2P:
        data = blobs[name]
        check(len(data) == _E2P_SIZE and data[:2] == b'\x15\x79' and
              len(set(data[2:])) > 1, _E2P_ERROR)
        files[name] = {'size': len(data), 'pci_domain': domain, 'sha256': hashlib.sha256(data).hexdigest()}
    check(blobs['e2p-2g.bin'] != blobs['e2p-5g.bin'], _E2P_ERROR)
    record = {'format': 'ultrawrt-wifi-v1', 'board': 'telstra,meteor2', 'slot': 'A',
              'source': 'nvcfg-ram', 'ssh_host': host, 'files': files}
    return (json.dumps(record, sort_keys=True, indent=2) + '\n').encode('ascii')


def verify_calibration(folder, expected_host=None):
    """Offline consistency and optional SSH binding. Never interpret paths from a manifest."""
    check(folder.is_dir() and not folder.is_symlink(), _E2P_ERROR)
    check_private_permissions(folder)

    def read(name, limit):
        path = regular(folder / name)
        check(path.stat().st_nlink == 1 and path.stat().st_size <= limit, _E2P_ERROR)
        check_private_permissions(path)
        with path.open('rb') as f:
            return f.read(limit + 1)

    raw = read('calibration.json', 2048)
    try:
        host = json.loads(raw.decode('ascii'))['ssh_host']
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Stop(_E2P_ERROR) from None
    if expected_host is not None:
        check(host == expected_host, 'Clé SSH A différente|Different slot A SSH key')
    blobs = {name: read(name, _E2P_SIZE) for name, _ in _E2P}
    check(raw == _calibration_manifest(blobs, host), _E2P_ERROR)


def backup_calibration(d, dest, secure_folder):
    """Use only the already pinned A transport and fixed remote commands."""
    state = d.guard(True)
    host = fingerprint(d.t.get_remote_server_key())
    before = _radio_hashes(d)
    blobs = {}
    for (name, _), expected in zip(_E2P, before):
        # Keep the existing transport size limit even for binary replies.
        path = '/mnt/vendor/nvcfg/' + name[:-4]
        data = d.run(f'test -f {path} && test ! -L {path} && head -c 131073 {path}', binary=True)
        check(hashlib.sha256(data).hexdigest() == expected, _E2P_ERROR)
        blobs[name] = data
    manifest = _calibration_manifest(blobs, host)
    check(_radio_hashes(d) == before and d.guard(True) == state, _E2P_ERROR)

    # Never reuse a directory, even when its previous backup is incomplete.
    dest.mkdir(mode=0o700)
    created = []
    try:
        secure_folder(dest)
        check_private_permissions(dest)
        for name, data in [*blobs.items(), ('calibration.json', manifest)]:
            path = dest / name
            with open(path, 'xb', opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                created.append(path)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        verify_calibration(dest, host)
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        dest.rmdir()
        raise



def backup(d, folder, pin, log, cancel):
    state = d.guard()
    check(_get('shutil').disk_usage(folder).free > 18 * 1024**3, '18 Gio libres requis|18 GiB free required')
    check(not (folder / 'backup.json').exists(), 'Choisir un dossier neuf|Choose a new folder')
    # The backup GPT lives at the end of this device, regardless of capacity.
    raw = d.run('cat /sys/class/block/mmcblk0/size')
    check(re.fullmatch(r'[1-9][0-9]{0,14}', raw) and int(raw) >= 1412160 + 524288 + 33,
          'Position GPT invalide|Invalid backup GPT position')
    sectors = int(raw)
    info = {'pin': pin, 'files': {}, 'sectors': sectors}
    for i in range(1, 56):
        check(not cancel.is_set(), 'Sauvegarde interrompue|Backup cancelled')
        n = 'p' + str(i) if i <= 51 else ('boot0', 'boot1', 'gpt-start', 'gpt-end')[i - 52]
        log(n, int(i * 99 / 55))
        if i <= 53:
            cmd = 'cat /dev/mmcblk0' + n
            size = int(d.run('cat /sys/class/block/mmcblk0' + n + '/size')) * 512
        else:
            size = (34 if i == 54 else 33) * 512
            cmd = 'dd if=/dev/mmcblk0 bs=512 ' + ('count=34' if i == 54 else f'skip={sectors - 33} count=33') + ' 2>/dev/null'
        p = folder / (n + '.img')
        with p.open('xb') as f:
            d.run(cmd, f=f)
        check(size > 0 and p.stat().st_size == size, 'Taille incorrecte|Size mismatch')
        h = _get('digest')(p)
        remote = d.sha(n) if i <= 53 else d.run(cmd + ' | sha256sum').split()[0]
        check(h == remote, 'Copie différente, reprendre dans un dossier neuf|Backup mismatch, retry in a fresh folder')
        info['files'][n] = h
    check(not cancel.is_set() and d.guard() == state, 'Sauvegarde interrompue|Backup interrupted')
    _get('save')(folder / 'backup.json', info)


def verify(folder, log, cancel, expected=None):
    b = _get('meta')(folder / 'backup.json', expected)
    for i, n in enumerate(['p' + str(j) for j in range(1, 52)] + ['boot0', 'boot1', 'gpt-start', 'gpt-end']):
        check(not cancel.is_set(), 'Annulé|Cancelled')
        log(n, i * 100 // 55)
        check(_get('digest')(folder / (n + '.img')) == b['files'][n], 'Copie altérée|Backup altered')
    return b


def images(folder, expected=None, *, installed=False):
    m = _get('meta')(folder / 'images.json', expected)
    if not installed:
        check(isinstance(m, dict) and m.get('openwrt') == OPENWRT, REBUILD)
    unit = _get('Mi')
    for f, size, sig in [('boot-A.img', 32, b'ANDROID!'), ('racine-A.img', 256, b'hsqs')]:
        p = _get('regular')(folder / f)
        with p.open('rb') as src:
            header = src.read(len(sig))
        check(header == sig and p.stat().st_size == size * unit and _get('digest')(p) == m[f],
              'Image incorrecte|Invalid image')
    check(m['backup'] == _get('digest')(folder / 'backup.json') and m['host'] == _get('digest')(folder / 'hote-a.known_hosts'),
          'Dossier incohérent|Mismatched folder')
    return m


def details(d):
    lines = d.run(r"""cat /proc/cmdline; uname -r; cat /etc/openwrt_release 2>/dev/null; cat /etc/telstra-build 2>/dev/null || true""").splitlines()
    slot = re.search(r'bootslot=([ab])\b', lines[0])

    def release(k):
        return next((l.split('=', 1)[1].strip("'\"") for l in lines if l.startswith(k + '=')), '—')

    radio = d.run('if command -v telstra-at >/dev/null; then telstra-at AT+CGMR 2>/dev/null | head -c 500; fi')
    radio = ' '.join(l for l in radio.splitlines() if l.strip() not in ('OK', 'AT+CGMR', 'ERROR'))
    return [slot[1].upper() if slot else '?', release('DISTRIB_DESCRIPTION'), release('DISTRIB_REVISION'),
            lines[1], radio[:100] or '—', d.misc()]


def auth(folder, ip, idx, a, pw, expected, key_pass=None):
    t = _get('ssh')(ip, idx, a)
    try:
        key = t.get_remote_server_key()
        if a:
            known = _get('regular')(folder / 'hote-a.known_hosts').read_text().split()
            check(known == ['ultrawrt-a', key.get_name(), key.get_base64()], 'Clé A différente|A host key mismatch')
            try:
                admin = paramiko.Ed25519Key.from_private_key_file(
                    str(_get('regular')(folder / 'admin_ed25519')), key_pass or None)
            except (paramiko.PasswordRequiredException, paramiko.SSHException) as exc:
                raise Stop('Clé A chiffrée ou phrase secrète invalide|Encrypted A key or invalid passphrase') from exc
            t.auth_publickey('root', admin)
        else:
            check(expected == _get('fingerprint')(key), 'Comparer et confirmer la clé SSH|Check and confirm the host key')
            t.auth_password('root', pw, fallback=False)
        return t
    except Exception:
        t.close()
        raise


def kit_inputs(directory, trusted, revision):
    directory = directory.resolve(strict=True)
    trusted = _get('regular')(trusted).resolve(strict=True)
    check(directory.is_dir() and not trusted.is_relative_to(directory)
          and re.fullmatch('[a-f0-9]{40}', revision), 'Kit invalide|Invalid kit')
    return directory, trusted, revision


def build(folder, sdk, log, cancel, kit=None, key_pass=None):
    _get('prerequisites')()
    check(not (folder / 'images.json').exists(), 'Images déjà créées|Images already built')
    _get('verify')(folder, log, cancel)
    with (folder / 'p41.img').open('rb') as f:
        check(hashlib.sha256(f.read(107885248)).hexdigest() == _get('STOCK'),
              'Version B différente du modèle testé|Stock firmware differs from reference')
    for n in ['root_pubk.pem', 'img_pubk.pem', 'img_prvk.pem']:
        check((sdk / n).is_file(), 'Clés SDK manquantes|Missing SDK keys')
    priv = folder / 'admin_ed25519'
    if not priv.exists():
        k = Ed25519PrivateKey.generate()
        enc = ser.BestAvailableEncryption(key_pass.encode('utf-8')) if key_pass else ser.NoEncryption()
        with priv.open('xb') as f:
            f.write(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.OpenSSH, enc))
    try:
        key = paramiko.Ed25519Key.from_private_key_file(str(_get('regular')(priv)), key_pass or None)
    except (paramiko.PasswordRequiredException, paramiko.SSHException) as exc:
        raise Stop('Clé A chiffrée ou phrase secrète invalide|Encrypted A key or invalid passphrase') from exc
    pub = folder / 'admin_ed25519.pub'
    line = 'ssh-ed25519 ' + key.get_base64() + '\n'
    if pub.exists():
        check(_get('regular')(pub).read_text(encoding='ascii') == line, 'Clé publique différente|Public key mismatch')
    else:
        with pub.open('x', encoding='ascii') as f:
            f.write(line)
    parsed_kit = _get('kit_inputs')(*kit) if kit is not None else None
    args = _get('build_command')(folder, sdk, parsed_kit)
    label = _get('BUILD_LABEL')
    log(label, 0)
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **_get('POPEN_KWARGS')) as p:
        last = label.split()[0]
        for row in p.stdout:
            if row.startswith(b'UW:'):
                last = row.decode().strip()[3:]
                log(last, -1)
        check(p.wait() == 0, 'Échec de construction • ' + last + '|Build failed • ' + last)
    files = ['boot-A.img', 'racine-A.img']
    for f in files:
        check(_get('digest')(folder / f) == (folder / (f + '.sha256')).read_text().split()[0],
              'Erreur de transfert|Transfer error')
    m = {f: _get('digest')(folder / f) for f in files}
    m.update(backup=_get('digest')(folder / 'backup.json'), host=_get('digest')(folder / 'hote-a.known_hosts'))
    # Both paths verified the exact same pin before packaging. Never reopen
    # the external kit to infer a version after its signature was checked.
    m['kernel'] = DEFAULT_KERNEL
    # Both kernel paths run the same mandatory rootfs package checks.
    m['openwrt'] = OPENWRT
    if parsed_kit is not None:
        m['kit_revision'] = parsed_kit[2]
    _get('save')(folder / 'images.json', m)
    _get('images')(folder)


def bound(d, folder, a):
    b = _get('meta')(folder / 'backup.json')
    if not a:
        check(_get('fingerprint')(d.t.get_remote_server_key()) == b['pin'], 'Autre modem|Device mismatch')
    # The vendor overlay is writable. Check only the known immutable SquashFS region.
    live = d.run('head -c 107885248 /dev/mmcblk0p41 | sha256sum').split()
    check(live and live[0] == _get('STOCK'), 'Base de secours B différente|Recovery system B mismatch')
    for n in ('p39', 'p40'):
        check(d.sha(n) == b['files'][n], 'B a changé|B changed')
    return b


def preflight(d):
    # Never use a flash-backed temporary directory, even in simulation.
    ready = d.run(r"""(
    set -e
    set -o pipefail || exit 1
    for app in blockdev dd mktemp zcat head hexdump sha256sum sync df awk reboot; do
        if [ "$app" = blockdev ] && ! command -v blockdev >/dev/null; then
            grep -qw bootslot=b /proc/cmdline || exit 1
            for n in 1 26 28; do
                test "$(cat /sys/class/block/mmcblk0p$n/ro)" = 0 || exit 1
            done
        else
            command -v "$app" >/dev/null || exit 1
        fi
    done
    awk '$5=="/tmp" {n++; if (/ - tmpfs /) mem++} END {exit !(n==1 && mem==1)}' /proc/self/mountinfo || exit 1
    echo ready
) || echo unavailable""")
    check(ready == 'ready', 'Outils du modem ou /tmp en RAM indisponibles|Missing device tools or RAM-backed /tmp')


def inactive(d):
    # B can be booted while a recovery tool has mounted A. Check direct
    # mounts, device-mapper holders and common loop-device aliases.
    ready = d.run(r"""set -e
for part in mmcblk0p26 mmcblk0p28; do
    id=$(cat /sys/class/block/$part/dev)
    awk -v id="$id" '$3==id {exit 1}' /proc/self/mountinfo
    for holder in /sys/class/block/$part/holders/*; do
        test ! -e "$holder"
    done
done
for backing in /sys/class/block/loop*/loop/backing_file; do
    test -e "$backing" || continue
    path=$(cat "$backing")
    case "$path" in
        */mmcblk0p26|*/mmcblk0p28|*/boot_a|*/rootfs_a) exit 1 ;;
    esac
done
echo idle""")
    check(ready == 'idle', 'Emplacement A occupé|Slot A in use')


def switch(d, before, new):
    permitted = {ORIG: (TRIAL,), FALL: (TRIAL,), TRIAL: (ACTIVE, ORIG), USED: (ACTIVE, ORIG), ACTIVE: (ORIG,)}
    check(new in permitted.get(before, ()) and d.misc() == before, 'Transition A/B refusée|A/B transition refused')
    payload = ''.join('\\%03o' % x for x in bytes.fromhex(new[16:]))
    d.run("""set -e
p=/dev/mmcblk0p1
f=$(mktemp /tmp/uw.XXXXXX)
trap 'rm -f "$f"; if command -v blockdev >/dev/null; then blockdev --setro "$p" || true; fi' EXIT
printf '%s' > "$f"
test "$(hexdump -v -e '1/1 "%%02x"' "$f")" = %s
if command -v blockdev >/dev/null; then blockdev --setrw "$p"; fi
test "$(cat /sys/class/block/${p##*/}/ro)" = 0
dd if="$f" of="$p" bs=1 seek=2056 count=8 conv=notrunc,fsync
sync
if command -v blockdev >/dev/null; then blockdev --setro "$p"; fi """ % (payload, new[16:]))
    check(d.misc() == new, 'État non confirmé, ne pas redémarrer|State unconfirmed, do not reboot')


def deploy(d, folder, write, log, cancel, manifest=None, *, previous=None):
    check(type(write) is bool, 'Mode invalide|Invalid mode')
    check(not write or (isinstance(manifest, str) and re.fullmatch('[0-9a-f]{64}', manifest)),
          'Simulation requise|Simulation required')
    state = d.guard()
    _get('preflight')(d)
    _get('inactive')(d)
    # Parse the same bytes that were hashed. Do not reopen a changed manifest
    # after the long verification of the backup.
    m = _get('images')(folder, manifest)
    check(valid_kernel(m.get('kernel')), 'Noyau absent ou refusé|Missing or rejected kernel')
    b = _get('verify')(folder, log, cancel, m['backup'])
    _get('bound')(d, folder, False)
    with (folder / 'p41.img').open('rb') as f:
        check(hashlib.sha256(f.read(107885248)).hexdigest() == _get('STOCK'), 'Version B différente|B version mismatch')
    if previous is None:
        check(b['files']['p26'] == b['files']['p39'] and b['files']['p27'] == b['files']['p40'],
              'A diffère du système B|A differs from stock B')
    else:
        check(state == ORIG and type(previous) is tuple and len(previous) == 3
              and all(re.fullmatch('[0-9a-f]{64}', h) for h in previous)
              and previous == tuple(b['files'][n] for n in ('p26', 'p28', 'p27'))
              and previous == tuple(d.sha(n) for n in ('p26', 'p28', 'p27'))
              and m.get('previous') and m.get('sequence', 0) > 0,
              'Ancien A ou sauvegarde modifié|Previous A or backup changed')
    for n, f in [('26', 'boot-A.img'), ('28', 'racine-A.img')]:
        check(d.sha('p' + n) in (b['files']['p' + n], m[f]), 'A a changé|Slot A changed')
    unit = _get('Mi')
    for n, f in [('26', 'boot-A.img'), ('28', 'racine-A.img')]:
        if not write or n == '26':
            check(not cancel.is_set(), 'Annulé|Cancelled')
        log(f, 30 if n == '26' else 65)
        with tempfile.TemporaryDirectory(dir=folder) as td:
            gz = Path(td) / 'image.gz'
            with (folder / f).open('rb') as src, gzip.open(gz, 'wb', compresslevel=1) as dest:
                shutil.copyfileobj(src, dest)
            ram = int(d.run("awk '/^MemAvailable:/{print $2}' /proc/meminfo")) * 1024
            free = int(d.run("df -k /tmp | tail -1 | awk '{print $4}'")) * 1024
            check(min(ram, free) > gz.stat().st_size + 64 * unit, 'RAM insuffisante|Insufficient RAM')
            path = '/tmp/uw-' + uuid.uuid4().hex
            try:
                d.run('umask 077; set -C; cat > ' + path, upload=gz)
                check(d.run('set -o pipefail; zcat ' + path + ' | sha256sum').split()[0] == m[f],
                      'Transfert altéré|Transfer mismatch')
                if not write or n == '26':
                    check(not cancel.is_set(), 'Annulé|Cancelled')
                if write:
                    check(_get('digest')(folder / 'images.json') == manifest and d.guard() == state
                          and d.sha('p' + n) in (b['files']['p' + n], m[f]),
                          'État modifié|State changed')
                    _get('inactive')(d)
                    d.run("""set -e
set -o pipefail
p=/dev/mmcblk0p%s
trap 'if command -v blockdev >/dev/null; then blockdev --setro "$p" || true; fi' EXIT
if command -v blockdev >/dev/null; then blockdev --setrw "$p"; fi
test "$(cat /sys/class/block/${p##*/}/ro)" = 0
zcat %s | dd of="$p" bs=1M conv=fsync
sync
if command -v blockdev >/dev/null; then blockdev --setro "$p"; fi
echo 3 > /proc/sys/vm/drop_caches""" % (n, path))
                    check(d.sha('p' + n) == m[f], 'Relecture incorrecte|Read-back failed')
                    _get('bound')(d, folder, False)
            finally:
                d.run('rm -f ' + path)
    if not write:
        check(not cancel.is_set() and d.guard() == state, 'Simulation interrompue|Simulation interrupted')
        _get('bound')(d, folder, False)
    if write:
        check(_get('digest')(folder / 'images.json') == manifest,
              'Manifeste modifié, démarrage annulé|Manifest changed, boot switch cancelled')
        check(d.guard() == state and d.sha('p26') == m['boot-A.img'] and d.sha('p28') == m['racine-A.img'],
              'Échec de vérification|Verification failed')
        _get('inactive')(d)
        _get('switch')(d, state, TRIAL)
        d.run('sync; (sleep 3; reboot) >/dev/null 2>&1 </dev/null &')


def finish(d, folder, back, *, expected=None):
    check(type(back) is bool, 'Mode invalide|Invalid mode')
    state = d.guard(True) if back else d.health()
    _get('preflight')(d)
    _get('bound')(d, folder, True)
    if not back:
        check(state in (TRIAL, USED), 'Essai A requis|Trial A required')
        m = _get('images')(folder, expected) if expected is not None else _get('images')(folder)
        version = m.get('kernel')
        check(valid_kernel(version) and
              re.fullmatch(re.escape(version) + r'([-+][a-zA-Z0-9._+-]+)?', d.run('uname -r')),
              'Version démarrée différente|Running kernel mismatch')
        # Read the immutable root rather than a possible overlay override.
        check(d.run("grep '^DISTRIB_RELEASE' /rom/etc/openwrt_release") == f"DISTRIB_RELEASE='{OPENWRT}'",
              'Version OpenWrt démarrée différente|Running OpenWrt release mismatch')
        check(d.sha('p26') == m['boot-A.img'], 'Image de démarrage différente|Boot image mismatch')
    if expected is not None:
        check(not back and state == USED and _get('digest')(folder / 'images.json') == expected,
              'Essai ou manifeste différent|Trial or manifest changed')
    _get('switch')(d, state, ORIG if back else ACTIVE)
    if back:
        d.run('sync; (sleep 3; reboot) >/dev/null 2>&1 </dev/null &')


class Tunnel(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, t):
        class Forward(socketserver.BaseRequestHandler):
            def handle(self):
                with t.open_channel('direct-tcpip', ('127.0.0.1', 80), self.client_address, timeout=10) as c:
                    while True:
                        for s in select.select([c, self.request], [], [], 60)[0]:
                            data = s.recv(32768)
                            if not data:
                                return
                            (self.request if s is c else c).sendall(data)

        super().__init__(('127.0.0.1', 0), Forward)
        self.t = t
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def close(self):
        self.shutdown()
        self.server_close()
        self.t.close()


BUILD_LABEL = 'Docker'
POPEN_KWARGS = {}

__all__ = [
    'os', 'socket', 'subprocess', 'json', 'time', 'hashlib', 'base64', 'ipaddress',
    're', 'gzip', 'shutil', 'uuid', 'tempfile', 'threading', 'select', 'socketserver',
    'Path', 'paramiko', 'Ed25519PrivateKey', 'ser',
    'Mi', 'STOCK', 'HEADER', 'ORIG', 'FALL', 'TRIAL', 'USED', 'ACTIVE', 'MIN_KERNEL',
    'Stop', 'check', 'valid_kernel', 'fingerprint', 'regular', 'digest', 'meta', 'save',
    'ssh', 'Device', 'backup_calibration', 'verify_calibration', 'backup', 'verify', 'images', 'details', 'auth', 'kit_inputs',
    'build', 'bound', 'preflight', 'inactive', 'switch', 'deploy', 'finish', 'Tunnel',
    'BUILD_LABEL', 'POPEN_KWARGS',
]


def export(namespace):
    """Populate a platform engine module and route hookable lookups through it."""
    global _HOST
    _HOST = namespace
    for name in __all__:
        if name not in namespace:
            namespace[name] = globals()[name]
