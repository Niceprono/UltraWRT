# SPDX-License-Identifier: GPL-2.0-only
"""Build and authenticate an allowlisted kernel kit, never a flash image."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

REVISION = '03986f7b23443897ffd5282b7848933e825eb063'
VERSION = '6.12.122'
LINUX = f'linux-{VERSION}.tar.xz'
PIN = '9996dbb27157f37ead16b49d64fef540a5a49e87165aeb129dd088d1dfc18f3a'
MODULES = {'mt76.ko', 'mt76-connac-lib.ko', 'mt7915e.ko'}
INPUTS = MODULES | {LINUX, 'UltraWRT.tar', 'port.tar', 'Image', 'mt6890-meteor2.dtb',
                    'config', 'toolchain.tsv', 'module-cert.pem'}
FILES = INPUTS | {'manifest.json', 'sbom.cdx.json', 'NOTES.md'}
SUMS = 'SHA256SUMS'
SIG = SUMS + '.sig'
SCOPE = 'ultrawrt-kernel-v1'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory(directory, expected):
    paths = list(directory.iterdir())
    require({item.name for item in paths} == expected, 'unexpected or missing file')
    require(all(not item.is_symlink() and item.is_file() and item.stat().st_size
                for item in paths), 'non-regular or empty file')


def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def checksums(directory):
    return ''.join(f'{digest(directory / name)}  {name}\n' for name in sorted(FILES)).encode()


def verify_module(path, certificate):
    # Linux include/linux/module_signature.h, scripts/sign-file.c, PKEY_ID_PKCS7.
    data = path.read_bytes()
    magic = b'~Module signature appended~\n'
    require(data.endswith(magic), 'missing module signature')
    header = len(data) - len(magic) - 12
    size = int.from_bytes(data[header + 8:header + 12], 'big')
    require(data[header:header + 8] == bytes([0, 0, 2, 0, 0, 0, 0, 0])
            and 0 < size < header, 'invalid signature trailer')
    with tempfile.TemporaryDirectory() as temp:
        blob = Path(temp) / 'content'
        blob.write_bytes(data[:header - size])
        # Only the certificate from the same build may verify this detached CMS.
        subprocess.run(['openssl', 'cms', '-verify', '-binary', '-inform', 'DER',
                        '-nointern', '-noverify', '-certfile', certificate, '-content', blob],
                       input=data[header - size:header], stdout=subprocess.DEVNULL, check=True)


def validate_output(directory, *, flat=False):
    """Check actual build products in addition to the signed manifest."""
    # Keep the CVE floor independent of the release pin.
    require(re.fullmatch(r'6\.12\.[1-9][0-9]{0,4}', VERSION) and
            int(VERSION.split('.')[2]) >= 119, 'CVE-2026-139281: unsafe kernel')
    lines = (directory / 'config').read_text().splitlines()
    require([line for line in lines if line.startswith('# Linux/')] ==
            [f'# Linux/arm64 {VERSION} Kernel Configuration'], 'unexpected kernel config version')
    expected = VERSION.encode('ascii')
    banners = re.findall(rb'Linux version ([0-9][^ \x00\n]{0,64}) ', (directory / 'Image').read_bytes())
    require(set(banners) == {expected}, 'unexpected kernel image version')
    modules = directory if flat else directory / 'modules'
    require({m.name for m in modules.glob('*.ko')} == MODULES, 'unexpected module list')
    for name in MODULES:
        require(re.findall(rb'vermagic=([^ \x00]+) ', (modules / name).read_bytes()) == [expected],
                'unexpected module version')
    cfg = set(lines)
    require({'CONFIG_MODULE_SIG_FORCE=y', 'CONFIG_INITRAMFS_SOURCE=""',
             'CONFIG_EXTRA_FIRMWARE=""', 'CONFIG_MT7915E=m'} <= cfg, 'invalid kernel config')


def validate_inputs(directory):
    require(digest(directory / LINUX) == PIN, 'Linux digest mismatch')
    validate_output(directory, flat=True)
    cert = directory / 'module-cert.pem'
    require(re.fullmatch(rb'-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+'
                         rb'-----END CERTIFICATE-----\n', cert.read_bytes()), 'invalid public certificate')
    for name in sorted(MODULES):
        verify_module(directory / name, cert)


def write_json(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + '\n', encoding='utf-8')


def metadata(directory, revision):
    require(re.fullmatch('[0-9a-f]{40}', revision), 'invalid project revision')
    return {'format': SCOPE, 'board': 'telstra,meteor2', 'linux': VERSION, 'slot': 'A',
            'ultrawrt': revision, 'dpusta': REVISION, 'flashable': False,
            'files': {name: digest(directory / name) for name in sorted(INPUTS)}}


def validate_manifest(directory):
    doc = json.loads((directory / 'manifest.json').read_bytes())
    require(isinstance(doc, dict) and isinstance(doc.get('ultrawrt'), str) and
            doc == metadata(directory, doc['ultrawrt']), 'bad manifest')


def prepare(directory, revision):
    inventory(directory, INPUTS)
    validate_inputs(directory)
    components = []
    for name, version, filename in [('UltraWRT', revision, 'UltraWRT.tar'),
                                    ('dpusta/kernel-port', REVISION, 'port.tar'),
                                    ('Linux', VERSION, LINUX)]:
        components.append({'type': 'operating-system' if name == 'Linux' else 'library',
                           'name': name, 'version': version,
                           'licenses': [{'license': {'id': 'GPL-2.0-only'}}],
                           'hashes': [{'alg': 'SHA-256', 'content': digest(directory / filename)}]})
    write_json(directory / 'sbom.cdx.json', {'bomFormat': 'CycloneDX', 'specVersion': '1.6',
                                             'version': 1, 'components': components})
    write_json(directory / 'manifest.json', metadata(directory, revision))
    (directory / 'NOTES.md').write_text(
        f'# UltraWRT {revision[:12]} · Linux 6.12.122 ARM64\n\n'
        f'Kernel kit for AW1000 Ultra only. Built from dpusta {REVISION} and '
        'the 6.12.122 UltraWRT patch. Includes kernel sources, config, board DTB and '
        'three matching Wi-Fi modules. No rootfs, device data or boot image. '
        'Never flash these files directly. No hardware validation implied. '
        'Authenticate SHA256SUMS with an independently trusted release key before use. '
        'See docs/Build.md in the UltraWRT source archive.\n', encoding='utf-8')
    (directory / SUMS).write_bytes(checksums(directory))


def verify(directory, trusted):
    inventory(directory, FILES | {SUMS, SIG})
    # Read exactly the bytes that will be authenticated. Never parse filenames from the kit.
    data = (directory / SUMS).read_bytes()
    subprocess.run(['ssh-keygen', '-Y', 'verify', '-f', trusted, '-I', 'ultrawrt',
                    '-n', SCOPE, '-s', directory / SIG], input=data, check=True)
    require(data == checksums(directory), 'file digest mismatch')
    validate_manifest(directory)
    validate_inputs(directory)
    return {line[66:]: line[:64] for line in data.decode().splitlines()}


def stage(directory, trusted, target, revision=None):
    """Verify before staging into a new local build tree. No extraction or device IO."""
    authenticated = verify(directory, trusted)
    if revision is not None:
        raw = (directory / 'manifest.json').read_bytes()
        require(hashlib.sha256(raw).hexdigest() == authenticated['manifest.json']
                and json.loads(raw)['ultrawrt'] == revision, 'unexpected signed revision')
    target.mkdir(mode=0o700, parents=True)
    try:
        (target / 'modules').mkdir(mode=0o700)
        for name in sorted(MODULES | {'Image', 'mt6890-meteor2.dtb', 'config'}):
            output = (target / 'modules' if name in MODULES else target) / name
            shutil.copyfile(directory / name, output)
            require(digest(output) == authenticated[name], 'copy failed')
    except BaseException:
        shutil.rmtree(target)
        raise


def sign(directory, key):
    inventory(directory, FILES | {SUMS})
    require((directory / SUMS).read_bytes() == checksums(directory), 'file digest mismatch')
    validate_manifest(directory)
    validate_inputs(directory)
    subprocess.run(['ssh-keygen', '-Y', 'sign', '-f', key, '-n', SCOPE, directory / SUMS], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare', 'sign', 'verify', 'check-output'])
    parser.add_argument('directory', type=Path)
    parser.add_argument('argument', nargs='?', help='commit SHA, signing key, or trusted allowed_signers file')
    parser.add_argument('--stage', type=Path, help='after verification, stage kernel files in a NEW directory')
    parser.add_argument('--revision', help='required UltraWRT commit for staging')
    args = parser.parse_args()
    if (args.argument is None) != (args.command == 'check-output'):
        parser.error('invalid arguments for this command')
    if args.revision is not None and not args.stage:
        parser.error('--revision requires --stage')
    if args.stage and args.command != 'verify':
        parser.error('--stage requires verify')
    try:
        source = args.directory.resolve(strict=True)
        if args.command == "check-output":
            validate_output(source)
        elif args.stage:
            stage(source, args.argument, args.stage, args.revision)
        else:
            {'prepare': prepare, 'sign': sign, 'verify': verify}[args.command](source, args.argument)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        raise SystemExit(str(exc))
