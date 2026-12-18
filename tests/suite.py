# SPDX-License-Identifier: GPL-2.0-only
"""Offline suite on Linux. Supply the pinned checkout as the only argument."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INT = ROOT/'integration'


def run(*args, cwd=ROOT):
    print('+', *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def integration(upstream):
    reference = json.loads((INT/'references.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)/'src'
        tree.mkdir()
        for name in reference['sha256']:
            dst = tree/name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((upstream/name).read_bytes())
            if name.endswith(('.sh','/telstra-cell','/telstra-monitor')):
                dst.chmod(0o755)
        prepare = [sys.executable, '-IB', INT/'preparer.py', tree]
        run(*prepare, cwd=tmp)
        patch = Path(tmp)/'interface-fr.patch'
        # Each desktop must be able to regenerate the same patch with only
        # its packaged resources. Windows also uses linux/resources.txt.
        resources = (ROOT/'linux/resources.txt').read_text().splitlines()
        mac = [row.split(' ', 1) for row in (ROOT/'macos/shared.txt').read_text().splitlines()]
        if sorted((a[14:], b) for a,b in mac if a.startswith('src/resources/')) != sorted((r,r) for r in resources):
            raise RuntimeError('Desktop resource lists disagree')
        package = Path(tmp)/'desktop'
        for name in resources:
            target = package/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT/name).read_bytes())
        run(sys.executable, '-IB', package/'integration/preparer.py', tree, cwd=package)
        if (package/'interface-fr.patch').read_bytes() != patch.read_bytes():
            raise RuntimeError('Packaged resources produced a different patch')
        run('git','apply','--check',patch,cwd=tree)
        run('git','apply',patch,cwd=tree)
        assert '6.12.118' not in (tree/'openwrt612/build-mac.sh').read_text()
        assert 'V=6.12.122' in (tree/'openwrt612/make-stub-apk.sh').read_text()
        for path in (INT/'racine').rglob('*'):
            if path.is_file():
                copy = tree/'full/cell'/path.relative_to(INT/'racine')
                if copy.read_bytes()!=path.read_bytes():
                    raise RuntimeError(copy)
        for source, dest in [('wan.sh','openwrt612/files/usr/libexec/telstra/wan.sh'),
                             ('plmn.tsv','openwrt612/files/usr/share/telstra/plmn.tsv'),
                             ('ultra-cell.c', 'full/at/ultra-cell.c'),
                             ('ultra-radio', 'openwrt612/files/usr/libexec/rpcd/ultra-radio'),
                             ('ultra-radio.json', 'openwrt612/files/usr/share/rpcd/acl.d/ultra-radio.json')]:
            assert (tree/dest).read_bytes() == (INT/'mobile'/source).read_bytes()
        assert (tree/'openwrt612/files/usr/libexec/rpcd/ultra-radio').stat().st_mode & 0o111
        for path in ['mobile/ultra-mobile','mobile/ultra-tune','extensions/ultra-extensions']:
            installed = tree/'openwrt612/files/usr/sbin'/Path(path).name
            if not installed.stat().st_mode & 0o111 or installed.read_bytes()!=(INT/path).read_bytes():
                raise RuntimeError(installed)
        run('git','apply','--reverse',patch,cwd=tree)
        patch.unlink()
        (Path(tmp)/'selection.json').unlink()
        (tree/'openwrt612/files/usr/sbin/telstra-monitor').write_text('changed')
        bad = subprocess.run(prepare,cwd=tmp,capture_output=True)
        if not bad.returncode or b'telstra-monitor' not in bad.stderr or patch.exists():
            raise RuntimeError('accepted modified base')
    print('Patch round-trip and rejection of changed input OK')


def main():
    if len(sys.argv)!=2:
        sys.exit('Usage: python3 -IB tests/suite.py PATH_TO_PINNED_PORT')
    upstream = Path(sys.argv[1]).resolve(strict=True)
    os.environ["ULTRAWRT_UPSTREAM"] = str(upstream)
    py = sys.executable, '-IB'
    integration(upstream)
    for script in ('tests/verifier.py','tests/status.py','tests/radio.py','tests/extensions.py',
                   'integration/network/test_profile.py','benchmarks/test_measure.py'):
        run(*py,script)
    run(*py,'integration/mobile/test_mobile.py',upstream)
    run(*py,'-m','unittest','discover','-s','tests/security')
    run('node','integration/test-luci.cjs')
    for file in sorted([ROOT/"tests/qemu-user.sh",*INT.rglob('*.sh'),INT/'racine/usr/libexec/rpcd/telstra-cell',
                        INT/'mobile/ultra-radio',INT/'mobile/ultra-mobile',INT/'mobile/ultra-tune',INT/'extensions/ultra-extensions',
                        ROOT/'linux/AppRun', *ROOT.glob('*/**/resources/build.sh')]):
        shell = 'bash' if 'bash' in file.read_text().splitlines()[0] else 'sh'
        run(shell,'-n',file)
    for path in ROOT.rglob('*.py'):
        compile(path.read_bytes(),str(path),'exec')
    print('Offline suite passed. Hardware not exercised.')


if __name__=='__main__':
    main()
