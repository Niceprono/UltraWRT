# SPDX-License-Identifier: GPL-2.0-only
"""Read-only slot inspection with synthetic block nodes and verified offsets."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'integration/slots'
ORIGINAL = (SRC/'ultra-slots').read_text()
ACTIVE = '00414230000000000f0201010e020101'
TRY = '00414230000000000f0{}00000e020101'


class Slots(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = p = Path(temp.name)
        self.misc = p/'mmcblk0p1'
        self.record(ACTIVE)
        self.command('arch', 'echo aarch64')
        self.command('devnum', '''n=${2##*mmcblk0p}
printf 'brw------- 1 0 0 179, %s Jan 1 00:00 mock\\n' "$n"''')
        for n,name,start,size in [
            (1,'misc',64,1024), (26,'boot_a',552000,65536),
            (27,'rootfs_sig_a',617536,1024), (28,'rootfs_a',618560,524288),
            (39,'boot_b',1345600,65536), (40,'rootfs_sig_b',1411136,1024),
            (41,'rootfs_b',1412160,524288)
        ]:
            self.partition(n,name,start,size)
        self.mount = p/'mountinfo'
        self.mount.write_text('16 24 179:28 / /rom ro,relatime - squashfs /dev/root ro\n')
        self.compat = p/'compatible'
        self.compat.write_bytes(b'telstra,meteor2\0mediatek,mt6890\0')
        self.cmdline = p/'cmdline'
        self.cmdline.write_text('quiet bootslot=a root=/dev/mmcblk0p28 console=none\n')
        self.box = os.environ.get('UW_BUSYBOX')
        if self.box:
            for app in ('awk','tr','cat','timeout','sha256sum','hexdump'):
                (p/app).symlink_to(self.box)
        elif not shutil.which('hexdump'):
            self.command('hexdump', """[ "$1 $2 $3 $4 $5 $6" = '-v -s 2048 -n 16 -e' ] || exit 2
exec python3 -c 'import pathlib,sys;print(pathlib.Path(sys.argv[1]).read_bytes()[2048:2064].hex())' "$8" """)
        code = (ORIGINAL.replace('PATH=/usr',f'PATH={p}:/usr')
                .replace('uname -m',f'{p}/arch').replace('ls -ln',f'{p}/devnum -ln')
                .replace('[ -b "$dev" ]','[ -f "$dev" ]')
                .replace('/sys/class/block/',f'{p}/sys/')
                .replace('/dev/mmcblk0p$',f'{p}/mmcblk0p$')
                .replace('/dev/mmcblk0p1\n',f'{p}/mmcblk0p1\n')
                .replace('/proc/self/mountinfo',str(self.mount))
                .replace('/proc/cmdline',str(self.cmdline))
                .replace('/proc/device-tree/compatible',str(self.compat)))
        self.assertNotIn('/dev/mmcblk0p1\n',code)
        self.assertNotIn('/dev/mmcblk0p$',code)
        (p/'rpc').write_text(code)

    def partition(self,n,name,start,size):
        d = self.root/'sys'/f'mmcblk0p{n}'
        d.mkdir(parents=True)
        (self.root/d.name).touch()
        for k,v in {'start':start,'size':size,'dev':f'179:{n}','ro':1,
                    'uevent':f'DEVNAME={d.name}\nPARTNAME={name}'}.items():
            (d/k).write_text(str(v)+'\n')

    def command(self, name, text):
        cmd = self.root/name
        cmd.write_text('#!/bin/sh\n'+text+'\n')
        cmd.chmod(0o700)

    def record(self, value):
        self.misc.write_bytes(b'x'*2048 + bytes.fromhex(value))

    def rpc(self, *args, invalid=False):
        sh = [self.box, 'ash'] if self.box else ['/bin/sh']
        result = subprocess.run(sh+['rpc',*args],capture_output=True,cwd=self.root,
                                input='{"path":"ignored"}',text=True,timeout=15)
        self.assertEqual(result.returncode,2 if invalid else 0,result)
        self.assertFalse(result.stderr)
        if not invalid:
            return json.loads(result.stdout)
        self.assertFalse(result.stdout)

    def test_contract(self):
        acl = json.loads((SRC/'ultra-slots.json').read_text())
        self.assertEqual(set(acl),{'ultrawrt-slots'})
        group = acl['ultrawrt-slots']
        self.assertEqual(set(group),{'description','read'})
        self.assertEqual(group['read'],{'ubus':{'ultra-slots':['status','fingerprints']}})
        self.assertEqual(self.rpc('list'),{'status':{},'fingerprints':{}})
        for bad in ('commit','back','write','submit','exec','trial'):
            self.rpc('call',bad,invalid=True)
        self.rpc('call','fingerprints','p50',invalid=True)
        self.rpc('call','status','',invalid=True)
        guard = ORIGINAL.split('layout() {\n',1)[1].split(' || return 1\n',1)[0]
        self.assertIn('spec[26]',guard)
        self.assertIn(guard,(ROOT/'integration/slotA-ipv6-trial.sh').read_text())

    def test_known_states(self):
        for value,a,b in [
            (ACTIVE,[15,2,1,1],[14,2,1,1]),
            ('00414230000000000e0201010f020101',[14,2,1,1],[15,2,1,1]),
            ('0041423000000000000000000f020101',[0,0,0,0],[15,2,1,1]),
            *((TRY.format(n),[15,n,0,0],[14,2,1,1]) for n in range(4))
        ]:
            self.record(value)
            before = self.misc.read_bytes()
            self.assertEqual(self.rpc('call','status'),{'active':'A','a':a,'b':b,'readonly_b':True})
            self.assertEqual(self.misc.read_bytes(),before)
        (self.root/'sys/mmcblk0p40/ro').write_text('0')
        self.assertFalse(self.rpc('call','status')['readonly_b'])

    def test_refuse_unknown_or_unstable(self):
        for value in (TRY.format(4),ACTIVE[:-2],'00'*16,ACTIVE[:16]+'ff'*8):
            self.record(value)
            self.assertEqual(self.rpc('call','status'),{'error':'record'})
        script = self.root/'rpc'
        script.write_text(script.read_text().replace('last=$(record)','last=changed'))
        self.record(ACTIVE)
        self.assertEqual(self.rpc('call','fingerprints'),{'error':'changed'})

    def test_target_and_geometry(self):
        for file,value,error in [
            (self.cmdline,'bootslot=b root=/dev/mmcblk0p41','target'),
            (self.cmdline,'bootslot=a bootslot=b root=/dev/mmcblk0p28','target'),
            (self.compat,'telstra,meteor2','target'),
            (self.compat,'qualcomm,aw1000','target'),
            (self.mount,'16 24 179:41 / /rom ro - squashfs /dev/root ro','layout'),
            (self.root/'sys/mmcblk0p26/dev','179:39','layout'),
            (self.root/'sys/mmcblk0p39/start','1345601','layout'),
            (self.root/'sys/mmcblk0p1/uevent','PARTNAME=data','layout')
        ]:
            old=file.read_bytes()
            file.write_text(value)
            self.assertEqual(self.rpc('call','fingerprints'),{'error':error})
            file.write_bytes(old)
        self.partition(33,'boot_a',1200000,1024)
        self.assertEqual(self.rpc('call','status'),{'error':'layout'})

    def test_hash_inputs(self):
        files = [self.root/f'mmcblk0p{p}' for p in (26,39)]
        for n,f in enumerate(files):
            f.write_bytes(bytes([n+1])*8192)
        h = self.rpc('call','fingerprints')
        self.assertEqual(h['boot_a'],hashlib.sha256(files[0].read_bytes()).hexdigest())
        self.assertEqual(h['boot_b'],hashlib.sha256(files[1].read_bytes()).hexdigest())
        for f in files:
            f.unlink()
            f.touch()
        # A failed read must never surface a partial hash. Status never calls SHA.
        script = self.root/'rpc'
        script.write_text(script.read_text().replace('timeout 5 sha256sum','false'))
        self.assertEqual(self.rpc('call','fingerprints'),{'error':'digest'})
        self.assertEqual(self.rpc('call','status')['active'],'A')


if __name__ == '__main__':
    unittest.main()
