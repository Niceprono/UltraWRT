# SPDX-License-Identifier: GPL-2.0-only
"""Offline operator tool. Never distribute the device-specific inbox."""
import argparse
import getpass
import os
from pathlib import Path
import tempfile

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .alpha3 import ADMIN, BOOT, DOMAIN, HOST, ROOT, admin_check, canonical, offer, private_copy, regular, require, sha
from .github_update import private, repository, seal


def publish(current, build, inbox, signer):
    require(isinstance(signer, Ed25519PrivateKey), 'Ed25519 required')
    for path in [current, build, inbox]:
        require(path.is_dir() and not path.is_symlink() and
                (os.name == 'nt' or path.stat().st_mode & 0o077 == 0), 'Use private directories')
    require(not any(inbox.iterdir()), 'Inbox must be empty')
    admin_check(current)
    admin_check(build)
    require(current.resolve() != build.resolve(), 'Choose a new build')
    release = offer(current, build)
    for name, expected in [(BOOT, release['boot']), (ROOT, release['root']), (HOST, release['host']),
                           (ADMIN+'.pub', release['admin']), ('images.json', sha(build/'images.json'))]:
        private_copy(build/name, inbox/name, expected)
    require(offer(current, inbox)==release, 'Build changed')
    raw = canonical(release)
    with (inbox/'update.json').open('xb') as f:
        f.write(raw)
    # The watcher only consumes complete signatures.
    with tempfile.NamedTemporaryFile(dir=inbox, delete=False) as f:
        f.write(signer.sign(DOMAIN+raw))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, inbox/'update.sig')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['current','build','inbox','signer']:
        parser.add_argument(name, type=Path)
    parser.add_argument('--github', metavar='OWNER/REPOSITORY',
                        help='Create encrypted assets in a new output directory instead of a local inbox')
    parser.add_argument('--aes', type=Path, help='External 32-byte encryption key')
    args = parser.parse_args()
    if (args.github is None) != (args.aes is None) or args.github == '':
        parser.error('Use --github and --aes together')
    require(all(p.resolve() not in args.signer.resolve().parents
                for p in (args.current,args.build,args.inbox)), 'Keep the signing key outside all three folders')
    raw = regular(args.signer, 16384).read_bytes()
    key = serialization.load_ssh_private_key(raw, getpass.getpass('Ed25519 passphrase: ').encode())
    if args.github:
        repository(args.github)
        private(args.inbox.parent)
        require(all(p.resolve() not in args.inbox.resolve().parents for p in (args.current, args.build)),
                'Keep the release separate from device folders')
        require(not args.inbox.exists() and not args.inbox.is_symlink(), 'Choose a new output directory')
        require(args.build.resolve() not in args.aes.resolve().parents, 'Keep AES key outside the build')
        with tempfile.TemporaryDirectory(dir=args.inbox.parent) as temp:
            publish(args.current, args.build, Path(temp), key)
            print(seal(args.current, Path(temp), args.inbox, args.github, key, args.aes))
    else:
        publish(args.current, args.build, args.inbox, key)
