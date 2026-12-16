# SPDX-License-Identifier: GPL-2.0-only
"""Private GitHub Releases transport. No SSH, installation or shell commands."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import sys
import tempfile
import time
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from . import alpha3 as flow
from .alpha3 import Refused, require

API = 'api.github.com'
CDN = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
       'github-releases.githubusercontent.com'}
MANIFEST, SIG, DATA = ('ultrawrt-a.' + ext for ext in ('json', 'sig', 'bin'))
DOMAIN = b'UltraWRT / encrypted GitHub release v1\0'
INVALID = 'Version GitHub non conforme|Invalid GitHub release'
CHUNK = 256 * 1024


def layout():
    # No archive paths, links or commands supplied by the server.
    return [(flow.BOOT, 32*flow.MiB), (flow.ROOT, 256*flow.MiB),
            (flow.HOST, 4096), (flow.ADMIN+'.pub', 4096), ('images.json', 16384),
            ('update.json', 4096), ('update.sig', 64)]


def repository(name):
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}', name),
            'Dépôt attendu au format compte/nom|Expected owner/repository')
    return name.lower()


def tag(sequence):
    return 'ultrawrt-a-%d' % sequence


def private(path):
    require(not str(path).startswith('\\\\') and not path.is_symlink() and
            (os.name == 'nt' or path.stat().st_mode & 0o077 == 0) and
            not any(p.lower().startswith(('onedrive','dropbox','google drive','cloudstorage','mobile documents'))
                    for p in path.resolve().parts),
            'Utilisez un emplacement privé hors synchronisation|Use a private, unsynced location')


def read_key(path, *folders):
    private(path)
    require(all(f.resolve() not in path.resolve().parents for f in folders)
            and flow.regular(path, 32).stat().st_size == 32,
            'Clé AES externe de 32 octets requise|External 32-byte AES key required')
    key = path.read_bytes()
    require(len(key) == 32, INVALID)
    return key


def descriptor(repo, sequence, sizes, digest):
    files = layout()
    require(isinstance(sizes, list) and len(sizes) == len(files)
            and all(type(n) is int and 0 < n <= limit for n, (_, limit) in zip(sizes, files))
            and sizes[:2] == [files[0][1], files[1][1]] and sizes[-1] == 64
            and isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest), INVALID)
    return dict(format=1, repo=repository(repo), tag=tag(sequence), target='telstra,meteor2',
                slot='A', sequence=sequence, sizes=sizes, sha256=digest)


def seal(current, inbox, output, repo, signer, keyfile):
    """Offline only. Export exactly three files into a new directory."""
    repo = repository(repo)
    for p in (current, inbox, output.parent):
        private(p)
    aes = read_key(keyfile, current, inbox, output)
    offer = flow.authenticate(current, inbox, signer.public_key())
    sizes = [flow.regular(inbox/name, limit).stat().st_size for name, limit in layout()]
    require(not output.exists() and not output.is_symlink(), 'Destination occupée|Destination exists')
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)/'release'
        stage.mkdir(mode=0o700)
        nonce = os.urandom(12)
        enc = Cipher(algorithms.AES(aes), modes.GCM(nonce)).encryptor()
        with (stage/DATA).open('xb') as out:
            out.write(nonce)
            for name, _ in layout():
                with (inbox/name).open('rb') as src:
                    while chunk := src.read(CHUNK):
                        out.write(enc.update(chunk))
            out.write(enc.finalize())
            out.write(enc.tag)
        require((stage/DATA).stat().st_size == sum(sizes)+28 and
                flow.authenticate(current, inbox, signer.public_key()) == offer, INVALID)
        meta = descriptor(repo, offer['sequence'], sizes, flow.sha(stage/DATA))
        raw = flow.canonical(meta)
        (stage/MANIFEST).write_bytes(raw)
        (stage/SIG).write_bytes(signer.sign(DOMAIN+raw))
        stage.rename(output)
    return meta['tag']


def tls_context():
    if sys.platform == 'darwin':
        return ssl.create_default_context(cafile='/etc/ssl/cert.pem')
    return ssl.create_default_context()


class GitHub:
    def __init__(self, repo, access, check):
        self.base = '/repos/'+repository(repo)
        require(re.fullmatch('[A-Za-z0-9_]{10,512}', access), 'Jeton GitHub requis|GitHub access required')
        self.access = access
        self.check = check
        self.context = tls_context()

    def get(self, suffix, limit, *, asset=False, missing=False, sink=None):
        host, path = API, self.base+suffix
        for hop in range(2):
            self.check()
            headers = {'User-Agent':'UltraWRT-Desktop', 'Accept-Encoding':'identity'}
            if host == API:
                headers.update({'Authorization':'Bearer '+self.access,
                                'Accept':'application/octet-stream' if asset else 'application/vnd.github+json'})
            conn = http.client.HTTPSConnection(host, timeout=15, context=self.context)
            try:
                conn.request('GET', path, headers=headers)
                with conn.getresponse() as res:
                    if res.status == 302 and asset and hop == 0:
                        url = urlsplit(res.getheader('Location', ''))
                        require(url.scheme == 'https' and url.netloc in CDN and url.path.startswith('/')
                                and not url.fragment, 'Redirection refusée|Redirect refused')
                        host, path = url.netloc, url.path+('?' + url.query if url.query else '')
                        continue
                    if res.status == 404 and missing:
                        return None
                    require(res.status == 200, 'GitHub inaccessible (HTTP %d)|GitHub unavailable (HTTP %d)'
                            % (res.status, res.status))
                    length = res.getheader('Content-Length')
                    require(res.getheader('Content-Encoding','identity') == 'identity'
                            and (length is None or 0 <= int(length) <= limit), INVALID)
                    data = bytearray()
                    count = 0
                    while True:
                        self.check()
                        block = res.read(min(CHUNK, limit+1-count))
                        if not block:
                            break
                        count += len(block)
                        require(count <= limit, INVALID)
                        if sink:
                            sink(block, count)
                        else:
                            data.extend(block)
                    require((not asset or count == limit) and (length is None or count == int(length)), INVALID)
                    return bytes(data)
            finally:
                conn.close()
        raise Refused(INVALID)

    def release(self, expected):
        info = json.loads(self.get('', 128*1024))
        require(info['private'] is True and info['full_name'].lower() == self.base[7:],
                'Dépôt GitHub privé dédié requis|Dedicated private GitHub repository required')
        raw = self.get('/releases/tags/'+expected, 512*1024, missing=True)
        if raw is None:
            return None
        release = json.loads(raw)
        require(release['tag_name'] == expected and release['draft'] is False
                and release['prerelease'] is False and isinstance(release['assets'], list), INVALID)
        return release['assets']

    def asset(self, assets, name, limit, sink=None):
        matches = [a for a in assets if a['name'] == name]
        require(len(matches) == 1, INVALID)
        item = matches[0]
        size, number = item['size'], item['id']
        require(item['state'] == 'uploaded' and type(number) is int and 0 < number < 2**63
                and type(size) is int and 0 < size <= limit and (name == MANIFEST or size == limit), INVALID)
        return self.get('/releases/assets/%d' % number, size, asset=True, sink=sink)


def extract(src, dest, meta, aes, check):
    with src.open('rb') as f:
        nonce = f.read(12)
        f.seek(-16, 2)
        dec = Cipher(algorithms.AES(aes), modes.GCM(nonce, f.read(16))).decryptor()
        f.seek(12)
        for (name, _), remaining in zip(layout()[:-1], meta['sizes'][:-1]):
            with (dest/name).open('xb') as out:
                while remaining:
                    check()
                    block = f.read(min(CHUNK, remaining))
                    require(block, INVALID)
                    out.write(dec.update(block))
                    remaining -= len(block)
        # Never expose a signature to the local watcher until GCM succeeds.
        signature = dec.update(f.read(64))
        dec.finalize()
        (dest/'update.sig').write_bytes(signature)


def download(current, folder, repo, access, key, keyfile, expected, log, cancel):
    """Return a verified private inbox, or None if the next release isn't present."""
    deadline = time.monotonic()+900

    def check():
        require(not cancel.is_set() and time.monotonic() < deadline,
                'Téléchargement arrêté ou délai dépassé|Download stopped or timed out')

    try:
        check()
        repo = repository(repo)
        private(current)
        private(folder)
        require(folder.is_dir() and folder.resolve() != current.resolve()
                and flow.identity(current) == expected, INVALID)
        aes = read_key(keyfile, current, folder)
        seq = json.loads((current/'images.json').read_bytes()).get('sequence', 0)
        require(type(seq) is int and 0 <= seq < 2**53, INVALID)
        seq += 1
        target = folder/tag(seq)
        require(not target.exists() and not target.is_symlink(),
                'Lot déjà présent, vérifiez-le hors ligne|Existing package, verify offline')
        log('GitHub · '+tag(seq), 2)
        client = GitHub(repo, access, check)
        assets = client.release(tag(seq))
        if assets is None:
            check()
            return None
        raw = client.asset(assets, MANIFEST, 4096)
        key.verify(client.asset(assets, SIG, 64), DOMAIN+raw)
        meta = json.loads(raw)
        require(raw == flow.canonical(descriptor(repo, seq, meta['sizes'], meta['sha256'])), INVALID)
        size = 28 + sum(meta['sizes'])
        require(shutil.disk_usage(folder).free > 2*size + 16*1024**2,
                'Espace disque insuffisant|Not enough disk space')
        with tempfile.TemporaryDirectory(prefix='.pending-', dir=folder) as tmp:
            src = Path(tmp)/DATA
            digest = hashlib.sha256()
            with src.open('xb') as out:
                def write(block, count):
                    out.write(block)
                    digest.update(block)
                    log('GitHub · SHA-256', 5+count*75//size)
                client.asset(assets, DATA, size, write)
            require(digest.hexdigest() == meta['sha256'], 'Empreinte incorrecte|Checksum mismatch')
            check()
            dest = Path(tmp)/'verified'
            dest.mkdir(mode=0o700)
            log('AES-256-GCM', 82)
            extract(src, dest, meta, aes, check)
            log('Ed25519 · A', 92)
            offer = flow.authenticate(current, dest, key)
            require(offer['previous'] == expected and offer['sequence'] == seq
                    and not target.exists() and not target.is_symlink(), INVALID)
            check()
            dest.rename(target)
        return target
    except (InvalidSignature, InvalidTag) as exc:
        raise Refused('Signature ou clé de déchiffrement incorrecte|Invalid signature or decryption key') from exc
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise Refused(INVALID) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise Refused('Échec HTTPS ou disque, vérifiez les accès|HTTPS or disk error, check access') from exc
