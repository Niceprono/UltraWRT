# SPDX-License-Identifier: GPL-2.0-only
"""One maintenance transaction. No sockets, timers or writes on import."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DOMAIN = b'UltraWRT desktop / meteor2 / private update v1\0'
BOOT, ROOT, HOST = 'boot-A.img', 'racine-A.img', 'hote-a.known_hosts'
ADMIN = 'admin_ed25519'
DEFAULT_KERNEL = '6.12.122'
# Exact rootfs release accepted by integration/durcir-rootfs.sh. An installed
# source can predate this field. Never infer a target release from its kernel.
OPENWRT = '25.12.7'
REBUILD = f'Reconstruire les images avec OpenWrt {OPENWRT}|Rebuild images with OpenWrt {OPENWRT}'
KERNELS = (DEFAULT_KERNEL,)
MIN_KERNEL = (6, 12, 119)  # CVE-2026-139281, stable 6.12 branch
MiB = 1024 * 1024
# Well-known SIDs are identical in every Windows language, unlike account names.
# SYSTEM, Administrators, CREATOR OWNER and OWNER RIGHTS.
PRIVATE_SIDS = {'S-1-5-18', 'S-1-5-32-544', 'S-1-3-0', 'S-1-3-4'}
# .NET only: Get-Acl can fail to load when PSModulePath comes from PowerShell 7.
NTFS_SCRIPT = """$ErrorActionPreference='Stop'
$p=$env:ULTRAWRT_ACL_PATH
if([IO.Directory]::Exists($p)){$i=[IO.DirectoryInfo]::new($p)}else{$i=[IO.FileInfo]::new($p)}
'User '+[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$i.GetAccessControl('Access').GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])|ForEach-Object{[string]$_.AccessControlType+' '+$_.IdentityReference.Value}"""


def parse_kernel(version, *, installed=False):
    require(isinstance(version, str) and re.fullmatch(r'6\.12\.(0|[1-9][0-9]{0,4})', version),
            'Version refusée|Version rejected')
    parsed = tuple(int(x) for x in version.split('.'))
    # Permit 6.12.118 as the source of a migration only, never as a target.
    require(parsed >= MIN_KERNEL or (installed and parsed == (6, 12, 118)),
            'Noyau refusé (CVE-2026-139281)|Kernel rejected (CVE-2026-139281)')
    return parsed


def ntfs_acl_private(output):
    """Accept only the current user and system SIDs. Unknown output is a refusal."""
    rows = [re.fullmatch(r'(User|Allow|Deny) (S-1-[0-9]+(?:-[0-9]+)+)', line.strip())
            for line in output.splitlines() if line.strip()]
    if not rows or not all(rows) or [r[1] for r in rows].count('User') != 1 or rows[0][1] != 'User':
        return False
    allowed = {r[2] for r in rows if r[1] == 'Allow'}
    return bool(allowed) and allowed <= PRIVATE_SIDS | {rows[0][2]}


def check_private_permissions(path):
    if os.name != 'nt':
        require(path.stat().st_mode & 0o077 == 0, 'Droits privés requis|Private permissions required')
        return
    shell = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32',
                         'WindowsPowerShell', 'v1.0', 'powershell.exe')
    # The path travels as data, never as part of the script.
    env = {**os.environ, 'ULTRAWRT_ACL_PATH': os.path.abspath(path)}
    try:
        res = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', NTFS_SCRIPT],
                             capture_output=True, timeout=30, env=env,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused('Droits privés NTFS invérifiables|Unable to verify NTFS private permissions') from exc
    require(res.returncode == 0 and ntfs_acl_private(res.stdout.decode('ascii', 'replace')),
            'Droits NTFS à réserver à votre compte Windows|Restrict NTFS access to your Windows account')


class Refused(Exception):
    """A failed check is never an instruction to retry a write."""


def require(ok, message):
    if not ok:
        raise Refused(message)


def regular(path, limit=None):
    require(path.is_file() and not path.is_symlink() and
            (limit is None or path.stat().st_size <= limit),
            'Fichier absent ou incorrect|Missing or invalid file')
    return path


def sha(path, count=None):
    with regular(path).open('rb') as f:
        if count is None:
            return hashlib.file_digest(f, 'sha256').hexdigest()
        h = hashlib.sha256()
        while count:
            data = f.read(min(count, MiB))
            require(data, 'Image incomplète|Truncated image')
            count -= len(data)
            h.update(data)
        return h.hexdigest()


def prefix(path):
    # SquashFS v4 bytes_used excludes the writable overlay on p28.
    with regular(path).open('rb') as f:
        header = f.read(96)
    require(len(header) == 96 and header[:4] == b'hsqs' and
            struct.unpack_from('<H', header, 28)[0] == 4, 'SquashFS v4 requis|SquashFS v4 required')
    n = struct.unpack_from('<Q', header, 40)[0]
    require(96 < n <= 256 * MiB and n <= path.stat().st_size, 'Taille SquashFS invalide|Invalid SquashFS length')
    return n, sha(path, n)


def identity(folder):
    return sha(regular(folder/'images.json', 16384))


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def offer(current, candidate):
    """Bind a release to one exact installation and its own admin key."""
    old_id = identity(current)
    old = json.loads((current/'images.json').read_bytes())
    new = json.loads(regular(candidate/'images.json', 16384).read_bytes())
    require(identity(current) == old_id and parse_kernel(new['kernel']) >= parse_kernel(old['kernel'], installed=True),
            'Version refusée|Version rejected')
    require(new.get('openwrt') == OPENWRT, REBUILD)
    seq = old.get('sequence', 0)
    require(type(seq) is int and 0 <= seq < 2**53, 'Compteur incorrect|Invalid sequence')
    require(sha(current/(ADMIN+'.pub')) == sha(candidate/(ADMIN+'.pub')),
            'Clé administrative différente|Different admin key')
    require(sha(candidate/HOST) == new['host'] and old['host'] != new['host'],
            'Nouvelle clé hôte requise|New host key required')
    for name, size, magic in ((BOOT, 32, b'ANDROID!'), (ROOT, 256, b'hsqs')):
        path = regular(candidate/name)
        with path.open('rb') as f:
            require(f.read(len(magic)) == magic and path.stat().st_size == size*MiB
                    and sha(path) == new[name], 'Image non conforme|Image mismatch')
    require(prefix(current/ROOT) != prefix(candidate/ROOT),
            'Système déjà installé|System already installed')
    return dict(target='telstra,meteor2', slot='A', previous=old_id, sequence=seq+1,
                kernel=new['kernel'], openwrt=new['openwrt'], admin=sha(current/(ADMIN+'.pub')), host=new['host'],
                boot=new[BOOT], root=new[ROOT])


def trusted_key(path, inbox):
    require(not path.is_symlink() and inbox.resolve() not in path.resolve().parents,
            'Clé de confiance externe requise|External trusted key required')
    key = serialization.load_ssh_public_key(regular(path, 4096).read_bytes().strip())
    require(isinstance(key, Ed25519PublicKey), 'Ed25519 requis|Ed25519 required')
    return key


def authenticate(current, inbox, key):
    raw = regular(inbox/'update.json', 4096).read_bytes()
    sig = regular(inbox/'update.sig', 64).read_bytes()
    try:
        key.verify(sig, DOMAIN + raw)
    except InvalidSignature as exc:
        raise Refused('Signature refusée|Invalid signature') from exc
    expected = offer(current, inbox)
    require(raw == canonical(expected), 'Mise à jour incompatible ou rejouée|Incompatible or replayed update')
    return expected


def onboard(device, folder, manifest, *, installed=False):
    """Only immutable bytes are comparable once the root overlay is live."""
    length, digest = prefix(folder/ROOT)
    require(device.sha('p26') == manifest[BOOT] and
            device.run('head -c %d /dev/mmcblk0p28 | sha256sum' % length).split()[0] == digest,
            'A ne correspond pas au dossier|A does not match this folder')
    release = device.run('uname -r')
    parse_kernel(manifest['kernel'], installed=installed)
    require(re.fullmatch(re.escape(manifest['kernel']) + r'([-+][a-zA-Z0-9._+-]+)?', release),
            'Noyau différent|Unexpected kernel')


def private_copy(src, dest, digest):
    with regular(src).open('rb') as reader, dest.open('xb') as writer:
        shutil.copyfileobj(reader, writer)
    require(sha(dest) == digest, 'Copie modifiée|Copy changed')


def stage(folder, current, inbox, release):
    for src, name, expected in ((inbox, BOOT, release['boot']), (inbox, ROOT, release['root']),
                                (inbox, HOST, release['host']), (current, ADMIN+'.pub', release['admin']),
                                (current, ADMIN, sha(current/ADMIN))):
        private_copy(src/name, folder/name, expected)


def load_admin_key(data, key_pass=None):
    phrase = key_pass.encode('utf-8') if isinstance(key_pass, str) and key_pass else (key_pass or None)
    try:
        return serialization.load_ssh_private_key(data, phrase)
    except (ValueError, TypeError) as exc:
        raise Refused('Clé administrateur ou phrase secrète invalide|Invalid admin key or passphrase') from exc


def admin_check(folder, key_pass=None):
    data = regular(folder/ADMIN, 16384).read_bytes()
    key = load_admin_key(data, key_pass)
    pub = key.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
    require(pub.startswith(b'ssh-ed25519 ') and pub == regular(folder/(ADMIN+'.pub'), 4096).read_bytes().strip(),
            'Clé administrateur incohérente|Inconsistent admin key')
    fields = regular(folder/HOST, 4096).read_bytes().split()
    require(len(fields) == 3 and fields[:2] == [b'ultrawrt-a', b'ssh-ed25519'] and
            isinstance(serialization.load_ssh_public_key(b' '.join(fields[1:])), Ed25519PublicKey),
            'Référence de A invalide|Invalid A host reference')


@contextmanager
def connection(api, folder, ip, idx, slot_a, pw, pin, wait=False, key_pass=None):
    deadline = time.monotonic() + (210 if wait else 0)
    if wait:
        time.sleep(12)
    while True:
        try:
            if slot_a and key_pass:
                transport = api.auth(folder, ip, idx, slot_a, pw, pin, key_pass=key_pass)
            else:
                transport = api.auth(folder, ip, idx, slot_a, pw, pin)
            break
        except (ConnectionRefusedError, TimeoutError, ConnectionResetError, OSError) as exc:
            if not wait or isinstance(exc, (FileNotFoundError, PermissionError)) or time.monotonic() >= deadline:
                raise
            time.sleep(4)
    try:
        yield api.Device(transport)
    finally:
        transport.close()


def record(folder, phase):
    # Never include paths, addresses, firmware contents or SSH credentials.
    with (folder/'steps.log').open('a', encoding='ascii') as f:
        f.write(phase + '\n')
        f.flush()
        os.fsync(f.fileno())


def wait_for_boot(d):
    deadline = time.monotonic()+200
    while d.run('if test -f /tmp/bootguard.ok && test -f /tmp/telstra/OK; then echo ready; fi') != 'ready':
        require(time.monotonic() < deadline, 'Démarrage non confirmé|Boot not confirmed')
        time.sleep(5)


def transaction(api, current, ip, idx, pw, pin, expected, log, cancel,
                *, inbox=None, key=None, connect=connection, on_change=None, key_pass=None):
    """Install from B, or update a known healthy A via B. Never retry a side effect."""
    update = inbox is not None
    require(bool(pw and pin and ip and idx) and current.is_dir() and not current.is_symlink()
            and identity(current) == expected and (key is not None) == update,
            'Session ou manifeste modifié|Session or manifest changed')
    require(not str(current).startswith('\\\\') and
            not any(x.lower().startswith(('onedrive','dropbox','google drive','cloudstorage','mobile documents'))
                    for x in current.resolve().parts), 'Dossier local privé requis|Private local folder required')
    check_private_permissions(current)
    release = authenticate(current, inbox, key) if update else None
    old = api.images(current, expected, installed=update)
    admin_check(current, key_pass)
    old_copy = api.verify(current, log, cancel, old['backup'])
    require(pin == old_copy['pin'] and not cancel.is_set(), 'Identité de B incorrecte ou arrêt|Wrong B identity or cancelled')
    parse_kernel(old['kernel'], installed=update)
    require(old['host']==sha(current/HOST), 'Image ou clé invalide|Invalid image or key')
    prefix(current/ROOT)
    if update:
        require(release['previous'] == expected and shutil.disk_usage(current).free > 20*1024**3,
                'Vérifiez la version et les 20 Gio libres|Check version and 20 GiB free')
    job = current/('alpha3-update' if update else 'alpha3-install')
    job.mkdir(mode=0o700)  # durable, exclusive, never silently replay an interrupted operation
    folder = current
    previous = None

    def step(code, title, percent):
        record(job, code)
        if on_change and code in ('return-b','trial'):
            on_change()
        log(title, percent)

    def open_link(target_folder, slot_a, pwd, wait=False):
        if slot_a and key_pass:
            return connect(api, target_folder, ip, idx, slot_a, pwd, pin, wait=wait, key_pass=key_pass)
        return connect(api, target_folder, ip, idx, slot_a, pwd, pin, wait=wait)

    if update:
        folder = job/'next'
        folder.mkdir(mode=0o700)
        stage(folder, current, inbox, release)
        admin_check(folder, key_pass)
        require(identity(current)==expected and sha(current/HOST)==old['host'],
                'Référence modifiée|Host reference changed')
        with open_link(current, True, '') as d:
            require(d.health() == api.ACTIVE and identity(current)==expected, 'A permanent requis|Permanent A required')
            api.bound(d, current, True)
            onboard(d, current, old, installed=True)
            require(not cancel.is_set(), 'Annulé|Cancelled')
            step('return-b','A → B',15)
            api.finish(d, current, True)

    with open_link(current, False, pw, wait=update) as d:
        require(d.guard() == api.ORIG, 'B normal requis|Normal B required')
        api.inactive(d)
        api.bound(d, current, False)
        if update:
            step('backup','B · SHA-256',25)
            api.backup(d, folder, pin, log, cancel)
            saved = api.verify(folder, log, cancel)
            api.bound(d, current, False)
            require(all(saved['files'][n] == old_copy['files'][n] for n in ('p39','p40'))
                    and saved['pin'] == pin, 'Secours modifié|Recovery changed')
            require(saved['files']['p26'] == old[BOOT] and
                    prefix(folder/'p28.img') == prefix(current/ROOT) and
                    saved['files']['p27'] == old_copy['files']['p27'] and
                    identity(current) == expected, 'Ancien A modifié|Previous A changed')
            previous = (saved['files']['p26'], saved['files']['p28'], saved['files']['p27'])
            api.save(folder/'images.json', {BOOT:release['boot'], ROOT:release['root'],
                     'host':release['host'], 'backup':sha(folder/'backup.json'),
                     'kernel':release['kernel'], 'openwrt':release['openwrt'],
                     'sequence':release['sequence'], 'previous':expected})
            expected = identity(folder)
        manifest = api.images(folder, expected)
        if not update:
            require(all(d.sha(n)==old_copy['files'][n] for n in ('p26','p27','p28')),
                    'Sauvegarde de A périmée|Stale backup of A')
        prefix(folder/ROOT)
        require(sha(folder/'backup.json') == manifest['backup'] and not cancel.is_set(),
                'Dossier modifié ou arrêt|Folder changed or cancelled')
        step('simulate','RAM · SHA-256',40)
        api.deploy(d, folder, False, log, cancel, expected, previous=previous)
        require(identity(folder)==expected and not cancel.is_set(), 'Simulation annulée|Simulation cancelled')
        step('trial','A · p26 + p28',65)
        api.deploy(d, folder, True, log, cancel, expected, previous=previous)

    step('await-a','A · SSH',80)
    require(identity(folder) == expected and sha(folder/HOST) == manifest['host'],
            'Clé de A modifiée|A host key changed')
    with open_link(folder, True, '', wait=True) as d:
        require(d.guard(True)==api.USED, 'Essai unique non confirmé|Single trial not confirmed')
        wait_for_boot(d)
        require(d.health()==api.USED and identity(folder)==expected,
                'État de A inattendu|Unexpected A state')
        api.bound(d, folder, True)
        onboard(d, folder, manifest)
        view = '/luci-static/resources/view/telstra/cellular.js'
        local = d.run('sha256sum /www'+view).split()[0]
        served = d.run('timeout 10 wget -q -O - http://127.0.0.1'+view+' | sha256sum').split()[0]
        require(re.fullmatch('[0-9a-f]{64}', local) and served == local != hashlib.sha256(b'').hexdigest(),
                'LuCI indisponible|LuCI unavailable')
        require(identity(folder)==expected and not cancel.is_set(), 'Validation interrompue|Validation interrupted')
        step('commit','A · validation',95)
        api.finish(d, folder, False, expected=expected)
        require(d.guard(True)==api.ACTIVE, 'Sélection non confirmée|Boot selection unconfirmed')
        api.bound(d, folder, True)
    step('complete','A · OK',100)
    return folder
