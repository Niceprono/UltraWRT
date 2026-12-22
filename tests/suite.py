# SPDX-License-Identifier: GPL-2.0-only
"""Offline suite on Linux. Supply the pinned checkout as the only argument."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
INT = ROOT/'integration'


def run(*args, cwd=ROOT):
    print('+', *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def reject_unsafe_kernel(upstream):
    """Exercise the same guard as the desktop and cross-compiler, without Linux sources."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        scripts = Path('kernel-port/scripts')
        (root/scripts).mkdir(parents=True)
        prepare = scripts/'prepare.sh'
        (root/prepare).write_bytes((upstream/prepare).read_bytes())
        run('git', 'apply', '--include=kernel-port/scripts/prepare.sh',
            '--include=kernel-port/scripts/check-kernel.sh', INT/'UltraWRT-6.12.122.patch', cwd=root)
        contents = (root/prepare).read_text()
        assert contents.index('apply.py') < contents.index('bash /p/scripts/check-kernel.sh') < contents.index('config.sh')
        target = root/'net/ipv6/netfilter/nf_conntrack_reasm.c'
        target.parent.mkdir(parents=True)
        # The presence of a single line of corrected code must not be sufficient.
        target.write_text('int prev_nhoff = netoff + offsetof(struct ipv6hdr, nexthdr);\n')
        for version, expected in [('6.12.118', b'requires Linux 6.12.122'), ('6.12.122', b'CVE-2026-139281')]:
            (root/'Makefile').write_text(f'kernelversion:\n\t@echo {version}\n')
            result = subprocess.run(['bash', scripts/'check-kernel.sh'], cwd=root, capture_output=True)
            if result.returncode == 0 or expected not in result.stderr:
                raise RuntimeError(f'Unsafe source guard failed for {version}: {result.stderr!r}')
    print('Old kernel and modified IPv6 source rejected')


def check_port(tree, tmp, revision):
    # Every platform and the signed kit verifier must agree on the port.
    for relative in ('tools/release/build.sh', 'tools/release/bundle.py', '.github/workflows/build.yml',
                     'windows/resources/build.sh','linux/src/resources/build.sh','macos/src/resources/build.sh'):
        source = (ROOT/relative).read_text()
        assert revision in source, relative
        if 'resources/' in relative:
            assert 'telstra-image8-PRIVATE.img 22' in source and 'owrt612-22-PRIVATE.img' in source
    sdk = (tree/'sdk-build.sh').read_text()
    assert sdk.count('-o /exp/out/telstra-bands ') == sdk.count('-o /exp/out/ultra-cell ') == 1
    stage = (tree/'openwrt612/build-mac.sh').read_text()
    assert 'install -m 755 out/telstra-bands' in stage
    # Fail before Docker is invoked for a missing, empty or non-executable helper.
    helper = tree/'out/telstra-bands'
    helper.parent.mkdir()
    for content in (None,b'',b'not executable'):
        if content is not None:
            helper.write_bytes(content)
            helper.chmod(0o644 if content else 0o755)
        result = subprocess.run(['bash',tree/'openwrt612/build-mac.sh','image8'],capture_output=True)
        assert result.returncode and b'Missing or non-executable out/telstra-bands' in result.stderr
    # Exercise the actual image 8 import on a tree containing the seventh 4.19 daemon.
    src,dst = Path(tmp)/'image8', Path(tmp)/'staged'
    loop = stage[stage.index('for p in opt/telstra/'):stage.index('# 2. the Cellular page')]
    for name in loop.split('for p in ')[1].split('; do')[0].split():
        if name == chr(92):
            continue
        target = src/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.touch()
    (src/'opt/telstra/bin/aqrd').touch()
    (src/'opt/telstra/lib').unlink()
    (src/'opt/telstra/lib').mkdir()
    run('bash','-ec','I8=$1; R=$2; '+loop,'stage',src,dst)
    assert {f.name for f in (dst/'opt/telstra/bin').iterdir()} == {
        'ccci_fsd','ccci_mdinit','mipc_wan_cli','mtk_netagent','nvram_daemon','thermal_core'}
    config = (tree/'openwrt612/build-in-container.sh').read_text()
    assert '98telstra-tune 99telstra-bandsteer' in config and 'S99telstra-bandsteer' in config
    assert 'ck "band selection wrapper and helper"' in config
    guard = config.split('# UltraWRT vendor check')[1].split('# End UltraWRT vendor check')[0]
    # Use substitute digests only in the test process. Verify both allowed branches.
    import hashlib
    pins = next(line.split()[0] for line in (tree/'ram/modem.list').read_text().splitlines()
                if line.endswith(' lib/libubus.so.20210603')).split(',')
    assert len(pins)==2
    for pin,blob in zip(pins,(b'first',b'second')):
        assert pin in guard
        guard = guard.replace(pin,hashlib.sha256(blob).hexdigest())
    lib = dst/'opt/telstra/lib/libubus.so.20210603'
    for blob in (None,b'first',b'second',b'untrusted'):
        if blob is not None:
            lib.write_bytes(blob)
        r = subprocess.run(['bash','-ec','R=$1; '+guard,'vendor',dst],capture_output=True)
        assert (r.returncode==0) == (blob in (b'first',b'second')), r.stderr
    for name in ('setup/fetch-tools.sh','sdk-build.sh','openwrt612/build-in-container.sh','openwrt612/build-mac.sh'):
        run('bash','-n',tree/name)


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
        check_port(tree, tmp, reference['revision'])
        assert '6.12.118' not in (tree/'openwrt612/build-mac.sh').read_text()
        assert 'V=6.12.122' in (tree/'openwrt612/make-stub-apk.sh').read_text()
        # One release for the tools archive, SDK, package indexes and label.
        version = reference['openwrt']
        assert f"DISTRIB_RELEASE='{version}'" in (INT/'durcir-rootfs.sh').read_text()
        for name in ('setup/fetch-tools.sh','sdk-build.sh','openwrt612/build-in-container.sh'):
            text = (tree/name).read_text()
            assert text.count(version) == 3 and '25.12.6' not in text, name
            assert patch.read_text().count('--- a/'+name+'\n') == 1, name
        for archive, digest in reference['archives'].items():
            name = 'sdk-build.sh' if '-sdk-' in archive else 'setup/fetch-tools.sh'
            lines = (tree/name).read_text().splitlines()
            pin = [i for i,line in enumerate(lines) if digest in line]
            extract = [i for i,line in enumerate(lines) if 'tar -xzf' in line or 'tar --zstd' in line]
            assert len(pin) == len(extract) == 1 and pin < extract, name
        config = (tree/'openwrt612/build-in-container.sh').read_text()
        assert 'S99ultra-shield' in config and 'K10ultra-shield' in config and 'P="$P curl ' in config
        targets = {'shield.init':'etc/init.d/ultra-shield', 'shield.rpc':'usr/libexec/rpcd/ultra-shield',
                   'ultra-shield.json':'usr/share/rpcd/acl.d/ultra-shield.json'}
        for name in ('ultra-shield','ultra-shield-lists','ultra-shield-stats','ultra-adguard',*targets):
            source = INT/'shield'/name
            installed = tree/'openwrt612/files'/targets.get(name,'usr/sbin/'+name)
            assert (package/'integration/shield'/name).read_bytes() == installed.read_bytes() == source.read_bytes()
            if not name.endswith('.json'):
                assert installed.stat().st_mode & 0o111
                run('sh','-n',installed)
        assert 'ultra-usage' not in config  # opt-in, no rc.d links
        packaged_tools = [
            ('inbox/ultra-inbox.json','usr/share/rpcd/acl.d/ultra-inbox.json'),
            ('selftest/ultra-selftest','usr/sbin/ultra-selftest'),
            ('usage/ultra-usage','usr/sbin/ultra-usage'),
            ('usage/usage.init','etc/init.d/ultra-usage'),
            ('usage/usage.config','etc/config/ultra_usage'),
            ('slots/ultra-slots','usr/libexec/rpcd/ultra-slots'),
            ('slots/ultra-slots.json','usr/share/rpcd/acl.d/ultra-slots.json'),
        ]
        for file, path in packaged_tools:
            installed = tree/'openwrt612/files'/path
            assert installed.read_bytes() == (INT/file).read_bytes()
            executable = not file.endswith(('.json','.config'))
            assert bool(installed.stat().st_mode & 0o111) == executable
            if executable:
                run('sh','-n',installed)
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
    reject_unsafe_kernel(upstream)
    for script in ('tests/verifier.py','tests/status.py','tests/radio.py','tests/extensions.py',
                   'integration/network/test_profile.py','benchmarks/test_measure.py'):
        run(*py,script)
    run(*py,'integration/mobile/test_mobile.py',upstream)
    # Minimal BusyBox awk can lack exponentiation, unlike the host's awk.
    busybox = os.environ.get('BUSYBOX') or shutil.which('busybox')
    if busybox:
        with tempfile.TemporaryDirectory() as d:
            ash = Path(d) / 'ash'
            ash.symlink_to(Path(busybox).resolve(strict=True))
            run('env', 'BUSYBOX=' + str(ash.resolve()), *py, 'tests/status.py')
            run('env', 'ULTRA_TEST_SH=' + str(ash), *py, 'integration/mobile/test_mobile.py', upstream, 'Radio')
    else:
        print('BusyBox unavailable. Extra ash and awk coverage skipped.')
    run(*py,'-m','unittest','discover','-s','tests/security')
    for test in ('test_shield.py','test_shield_stats.py','test_shield_lists.py','test_adguard.py'):
        run(*py, 'tests/'+test)
    run(*py, 'tests/test_slots.py')
    run(*py, 'tests/test_usage.py')
    run(*py, 'tests/test_guest.py')
    run(*py, 'tests/test_selftest.py')
    if busybox:
        run('env', 'UW_BUSYBOX=' + str(Path(busybox).resolve()), *py, 'tests/test_selftest.py')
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
