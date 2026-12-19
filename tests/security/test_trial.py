# SPDX-License-Identifier: GPL-2.0-only
"""Exercise complete host-side control flow. Stub SSH never executes its payload."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'integration/slotA-ipv6-trial.sh'
STUB = r'''#!/bin/bash
set -eu
case "$*" in
  *StrictHostKeyChecking=yes*GlobalKnownHostsFile=/dev/null*) ;;
  *) exit 99 ;;
esac
cmd="${!#}"
printf '%s\n' "$cmd" >> "$TRACE"
case "$cmd" in
    root@*) exit 0 ;;
    *device-tree*) echo "aarch64 ${CAPACITY:-30547968} ${SOC:-mediatek,mt6890} ${BOARD:-telstra,meteor2} " ;;
    *cmdline*) echo "${SLOT:-bootslot=a root=/dev/mmcblk0p28 6.12.122}" ;;
    expected=*) sh -n -c "$cmd"; exit "${LAYOUT:-0}" ;;
    *skip=2048*)
        if test -f "$TRACE.once"; then
            echo "${NEXT:-00414230000000000f0000000e020101}"
        else
            touch "$TRACE.once"
            echo "${MISC:-00414230000000000f0000000e020101}"
        fi ;;
    *bootguard.ok*) exit "${HEALTH:-0}" ;;
    *dropbear.main*) exit "${POLICY:-0}" ;;
    *CGMR*) echo "Modem : OK" ;;
    *mmcblk0p39*sha256sum*) printf '%064d\n' 0 ;;
    *'p%s=%s'*) echo "p26=ok" ;;
    *'of=/dev/mmcblk0p1 '*) bash -n -c "$cmd"; exit 1 ;;
    *) exit 98 ;;
esac
'''


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for script, contents in [('ifconfig', '#!/bin/sh\necho status: active\n'), ('ssh', STUB)]:
            path = self.base / script
            path.write_text(contents)
            path.chmod(0o700)
        for kind, alias in [('ed25519', 'ultrawrt-a'), ('ecdsa', 'ultrawrt-en0')]:
            path = self.base / kind
            subprocess.run(['ssh-keygen', '-q', '-t', kind, '-C', '', '-N', '', '-f', path], check=True)
            path.with_suffix('.pin').write_text(alias + ' ' + path.with_suffix('.pub').read_text())
        self.trace = self.base / 'trace'

    def attempt(self, step, expected=True, **kwargs):
        self.trace.write_text('')
        self.trace.with_suffix('.once').unlink(missing_ok=True)
        result = subprocess.run(['bash', SCRIPT, step], text=True, capture_output=True,
            env=dict(PATH=str(self.base)+':'+os.environ['PATH'], LOG_ROOT=str(self.base), IFACE='uwtest0',
                     ROUTER_A_LL='fe80::1234', ROUTER_B_LL='fe80::5678', DRYRUN='1', TRACE=str(self.trace),
                     SLOTA_HOST_PUB=str(self.base/'ed25519.pin'), SLOTB_HOST_PUB=str(self.base/'ecdsa.pin'),
                     ADMIN_KEY=str(self.base/'ed25519')) | kwargs)
        self.assertEqual(result.returncode == 0, expected, result.stderr)
        trace = self.trace.read_text()
        for forbidden in ('of=/dev/', 'reboot', '--setrw', 'AT+COPS', 'ip -br link'):
            self.assertNotIn(forbidden, trace)
        self.assertNotIn('fe80:', result.stdout)
        for log in self.base.glob('slotA-logs-*/*.txt'):
            self.assertNotIn('fe80:', log.read_text())

    def test_slot_a(self):
        for step in ('commit','back','verify-a','luci-tunnel'):
            with self.subTest(step=step):
                self.attempt(step)

    def test_emmc_sizes(self):
        for size in ('30547968','20365312'):
            self.attempt('back', CAPACITY=size)
            self.assertIn('boot_a:552000:65536', self.trace.read_text())
        self.attempt('back',False,CAPACITY='unexpected')
        self.attempt('back',False,SOC='mediatek,mt7986')

    def test_kernel_floor_keeps_recovery(self):
        old = 'bootslot=a root=/dev/mmcblk0p28 6.12.118'
        self.attempt('commit', False, SLOT=old)
        self.attempt('commit', False, SLOT=old, EXPECTED_KERNEL='6.12.118')
        self.assertEqual(self.trace.read_text(), '')
        self.attempt('back', SLOT=old, EXPECTED_KERNEL='6.12.118')
        self.attempt('verify-a', False, EXPECTED_KERNEL='6.12.')

    def test_slot_b(self):
        for step in ('status', 'kernel-restore'):
            with self.subTest(step=step):
                self.attempt(step, SLOT='bootslot=b root=/dev/mmcblk0p41 4.19.190', MISC='00414230000000000e0201010f020101')

    def test_refuse_before_ssh(self):
        for params in ({'ROUTER_A_LL': '::1'}, {'ROUTER_A_LL': 'fe80::1%elsewhere'},
                       {'IFACE':'../eth0'}, {'ROUTER_A_LL':'untrusted.invalid'}, {'EXPECTED_KERNEL':'.*'}):
            with self.subTest(params=params):
                self.attempt('back', False, **params)
                self.assertEqual(self.trace.read_text(), '')
        path = self.base / 'ed25519.pin'
        path.write_text(path.read_text() * 2)
        self.attempt('luci-tunnel', False)
        self.assertEqual(self.trace.read_text(), '')

    def test_no_write_on_bad_state(self):
        for params in ({'LAYOUT':'1'}, {'BOARD':'wrong'}, {'SLOT':'bootslot=b root=/dev/mmcblk0p41 4.19.190'},
                       {'SLOT':'bootslot=a root=/dev/mmcblk0p28 6.12.1220', 'EXPECTED_KERNEL':'6.12.122'},
                       {'MISC':'unexpected'}, {'NEXT':'changed'}):
            with self.subTest(params=params):
                self.attempt('back', False, DRYRUN='', **params)

    def test_storage_guard(self):
        # Execute the exact remote check against a synthetic sysfs/mount table.
        command = SCRIPT.read_text().split("<<'LAYOUT'\n")[1].split('\nLAYOUT')[0]
        # Standalone Desktop and the standalone shell utility must run the same
        # read-only geometry check before either can reach an eMMC write.
        geometry=command.split('for p in 1 26')[0]
        self.assertIn(geometry, (SCRIPT.parents[1]/'desktop/core_engine.py').read_text())
        command = command.replace('/sys/', './sys/').replace('/proc/self/mountinfo', 'mountinfo')
        command = command.replace('test -b "$dev"', 'test -n "$dev"')
        stat = self.base/'stat'
        stat.write_text('#!/bin/sh\nprintf "b3 %x\\n" "${3##*p}"\n')
        stat.chmod(0o700)
        # The sig offsets here fit the gaps on the fixture. Only the five
        # starts documented by dpusta are mandatory on a device.
        layout={1:('misc',64,1024),26:('boot_a',552000,65536),
                27:('rootfs_sig_a',617536,1024),28:('rootfs_a',618560,524288),
                39:('boot_b',1345600,65536),40:('rootfs_sig_b',1411136,1024),
                41:('rootfs_b',1412160,524288),50:('user_data',2100000,17000000)}
        block=self.base/'sys/class/block'
        for n,(label,start,size) in layout.items():
            dev = block/f'mmcblk0p{n}'
            dev.mkdir(parents=True)
            (dev/'dev').write_text(f'179:{n}')
            (dev/'start').write_text(f'{start}\n')
            (dev/'size').write_text(f'{size}\n')
            (dev/'uevent').write_text(f'DEVNAME=mmcblk0p{n}\nPARTNAME={label}\n')
        def check(expect=True, root=41, fs='tmpfs', extra=''):
            (self.base/'mountinfo').write_text(
                f'1 0 179:{root} / /rom ro,relatime - squashfs /dev/root ro\n'
                f'2 0 0:10 / /tmp rw - {fs} tmpfs rw\n'+extra)
            p = subprocess.run(['sh','-c',command],cwd=self.base,
                env={'expected':'41','PATH':str(self.base)+':/usr/bin:/bin'})
            self.assertEqual(p.returncode==0, expect)
        check()
        for n,(label,start,size) in layout.items():
            if n in (1,26,28,39,41):
                for key,bad in [('start',str(start+1)),('size',str(size-1)),
                                ('uevent','PARTNAME=wrong'),('uevent','DEVTYPE=partition'),
                                ('uevent',f'PARTNAME={label}\nPARTNAME={label}')]:
                    with self.subTest(n=n,key=key,bad=bad):
                        path=block/f'mmcblk0p{n}'/key
                        keep=path.read_text()
                        path.write_text(bad+'\n')
                        check(False)
                        path.write_text(keep)
        for n,key,bad in [(27,'size','1'), (40,'uevent','PARTNAME=rootfs_sig_a'),
                          (50,'uevent','PARTNAME=boot_a'), (50,'start','1412170'),
                          (1,'start','64.0')]:
            with self.subTest(n=n,key=key,bad=bad):
                path=block/f'mmcblk0p{n}'/key
                keep=path.read_text()
                path.write_text(bad+'\n')
                check(False)
                path.write_text(keep)
        dev=block/'mmcblk0p26'
        dev.rename(block/'mmcblk0p25')
        check(False)
        (block/'mmcblk0p25').rename(dev)
        check(False, root=28)
        check(False, fs='ext4')
        check(False, extra='4 0 179:28 / /mnt rw - ext4 root rw\n')
        dev = self.base/'sys/class/block/mmcblk0p26'
        (dev/'dev').write_text('179:39')
        check(False)
        (dev/'dev').write_text('179:26')
        # Some BusyBox builds lack stat -L. Exercise the exact ls parser,
        # including both common layouts and a mismatched device number.
        stat.write_text('#!/bin/sh\nexit 1\n')
        listing = self.base/'ls'
        for fields, valid in [('179, $part', True), ('179,$part', True),
                              ('179,39', False), ('179,', False), ('bogus', False)]:
            with self.subTest(fields=fields):
                listing.write_text('#!/bin/sh\npart=${2##*p}\n'
                                   'echo "brw------- 1 0 0 ' + fields + ' Jan 1 00:00 $2"\n')
                listing.chmod(0o700)
                check(valid)
        listing.write_text('#!/bin/sh\npart=${2##*p}\n'
                           'echo "brw------- 1 0 0 179,$part Jan 1 00:00 $2"\n')
        check()
        holder = dev/'holders/dm-0'
        holder.parent.mkdir()
        holder.touch()
        check(False)
        holder.unlink()
        backing = self.base/'sys/class/block/loop0/loop/backing_file'
        backing.parent.mkdir(parents=True)
        backing.write_text('/dev/block/rootfs_a')
        check(False)

    def test_listener_policy(self):
        # Run the exact awk expression from check_health_a on synthetic /proc rows.
        awk = SCRIPT.read_text().split('    awk "\n')[1].split('    " /proc/net/tcp')[0]
        awk = awk.replace(chr(92) + '$', '$').replace(chr(92) + '"', '"')
        local = '0: 0100007F:0050 00000000:0000 0A\n'
        for addr, expected in (('00000000:0016', True), ('00000000:0050', False),
                               ('00000000:01BB', False), ('0' * 32 + ':0017', False),
                               ('0' * 32 + ':2800', False)):
            rows = local + '1: ' + addr + ' 00000000:0000 0A\n'
            self.assertEqual(subprocess.run(['awk', awk], input=rows, text=True).returncode == 0, expected)
        self.assertNotEqual(subprocess.run(['awk', awk], input='', text=True).returncode, 0)

    def test_no_commit_on_unhealthy_slot(self):
        for flags in ({'HEALTH':'1'}, {'POLICY':'1'}):
            self.attempt('commit', False, DRYRUN='', **flags)


if __name__ == '__main__':
    unittest.main()
