# SPDX-License-Identifier: GPL-2.0-only
"""Isolated A/B transactions. No SSH, discovery, subprocess or device access."""
from contextlib import contextmanager
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as ser

repo = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(repo), str(repo/'linux/src')]
import engine as api
from desktop import alpha3 as flow
from desktop.sign_update import publish


def digest(data):
    return hashlib.sha256(data).hexdigest()


def public(key):
    return key.public_key().public_bytes(ser.Encoding.OpenSSH, ser.PublicFormat.OpenSSH)


class Hardware:
    def __init__(self):
        self.blocks = {'p'+str(i):bytes(512) for i in range(1,52)}
        self.blocks.update(boot0=bytes(512), boot1=bytes(512))
        self.state = api.ORIG
        self.writes = []
        self.pending = None
        self.error = None
        self.connections = []

    @contextmanager
    def connect(self, engine, folder, ip, idx, a, pw, pin, wait=False):
        self.connections.append(a)
        if self.error == 'lost' and self.state == api.TRIAL:
            raise TimeoutError()
        if self.state == api.TRIAL and a:
            self.state = api.USED
        yield self

    def guard(self, a=False):
        if a != (self.state in (api.ACTIVE,api.USED)):
            raise api.Stop('wrong slot')
        return self.state

    def health(self):
        if self.error == 'health' and self.state == api.USED:
            raise api.Stop('health')
        return self.guard(True)

    def misc(self):
        return self.state

    def sha(self, n):
        return digest(self.blocks[n])

    def run(self, cmd, f=None, upload=None):
        if upload:
            with gzip.open(upload) as src:
                self.pending = src.read()
        elif cmd == 'cat /sys/class/block/mmcblk0/size':
            return '20365312'
        elif cmd.startswith('cat /sys/class/block/'):
            return str(len(self.blocks[cmd.split('mmcblk0')[1].split('/')[0]])//512)
        elif cmd.startswith('cat /dev/mmcblk0'):
            f.write(self.blocks[cmd.split('mmcblk0')[1]])
        elif cmd.startswith('dd if=/dev/mmcblk0 '):
            data = bytes(512*(34 if 'count=34' in cmd else 33))
            if f:
                f.write(data)
            else:
                return digest(data)
        elif cmd.startswith('head -c'):
            return digest(self.blocks['p28'][:int(cmd.split()[2])])
        elif cmd=="grep '^DISTRIB_RELEASE' /rom/etc/openwrt_release":
            return "DISTRIB_RELEASE='25.12.6'" if self.error=='old-root' else "DISTRIB_RELEASE='25.12.7'"
        elif cmd=='uname -r':
            return next(self.releases) if hasattr(self, 'releases') else '6.12.122'
        elif 'for app in blockdev' in cmd or 'bootguard.ok' in cmd:
            return 'ready'
        elif 'for part in mmcblk0p26' in cmd:
            return 'idle'
        elif 'MemAvailable' in cmd or 'df -k' in cmd:
            return '1000000'
        elif cmd.startswith('set -o pipefail; zcat '):
            return digest(self.pending) if self.error!='ram' else digest(b'corrupt')
        elif 'seek=2056' in cmd:
            target, = [v for v in (api.TRIAL,api.ACTIVE,api.ORIG) if v[16:] in cmd]
            self.writes.append(target)
            self.state = target
        elif 'of="$p"' in cmd:
            target = cmd.split('p=/dev/mmcblk0')[1].splitlines()[0]
            assert target in ('p26','p28') and self.state==api.ORIG
            self.writes.append(target)
            self.blocks[target] = self.pending if self.error!='readback' else bytes(512)
        elif 'cellular.js' in cmd:
            return digest(b'' if self.error=='web' else b'ui')
        elif 'reboot' in cmd or cmd.startswith('rm -f'):
            return ''
        else:
            raise AssertionError(cmd)


class Transaction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old, self.new, self.inbox = [self.root/n for n in ('current','release','inbox')]
        for f in (self.old,self.new,self.inbox):
            f.mkdir(mode=0o700)
        self.device = Hardware()
        self.before = {n:self.device.sha(n) for n in ('p39','p40','p41')}
        self.cancel = threading.Event()
        self.signer = Ed25519PrivateKey.generate()
        for p in (patch.object(api,'Mi',4096), patch.object(flow,'MiB',4096),
                  patch.object(api,'STOCK',digest(bytes(512))),
                  patch.object(api,'bound',side_effect=self.bound),
                  patch.object(api,'auth',side_effect=AssertionError('SSH forbidden')),
                  patch.object(api.shutil,'disk_usage',return_value=type('Space',(),{'free':30*1024**3}))):
            p.start()
            self.addCleanup(p.stop)
        admin = Ed25519PrivateKey.generate()
        for i,folder in enumerate((self.old,self.new),1):
            api.backup(self.device,folder,'pin',self.log,self.cancel)
            (folder/flow.ADMIN).write_bytes(admin.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,ser.NoEncryption()))
            (folder/(flow.ADMIN+'.pub')).write_bytes(public(admin))
            (folder/flow.HOST).write_bytes(b'ultrawrt-a '+public(Ed25519PrivateKey.generate()))
            (folder/flow.BOOT).write_bytes((b'ANDROID!'+bytes([i])).ljust(32*4096,b'\0'))
            data = bytearray(256*4096)
            data[:4] = b'hsqs'
            struct.pack_into('<H',data,28,4)
            struct.pack_into('<Q',data,40,4096)
            data[123] = i
            (folder/flow.ROOT).write_bytes(data)
            api.save(folder/'images.json',{flow.BOOT:flow.sha(folder/flow.BOOT),flow.ROOT:flow.sha(folder/flow.ROOT),
                     'host':flow.sha(folder/flow.HOST),'backup':flow.sha(folder/'backup.json'),'kernel':'6.12.122','openwrt':'25.12.7'})
        self.expected = flow.identity(self.old)

    def bound(self,d,folder,a):
        if any(d.sha(n)!=v for n,v in self.before.items()):
            raise api.Stop('B drift')

    def log(self, *args):
        pass

    def prepare(self):
        self.device.state = api.ACTIVE
        for n,name in [('p26',flow.BOOT),('p28',flow.ROOT)]:
            self.device.blocks[n] = (self.old/name).read_bytes()
        publish(self.old,self.new,self.inbox,self.signer)

    def execute(self, update=False):
        args = dict(inbox=self.inbox,key=self.signer.public_key()) if update else {}
        return flow.transaction(api,self.old,'fixture',1,'dummy','pin',self.expected,self.log,self.cancel,
                                connect=self.device.connect,**args)

    def test_install(self):
        self.assertEqual(self.execute(),self.old)
        self.assertEqual(self.device.writes,['p26','p28',api.TRIAL,api.ACTIVE])
        self.assertEqual(self.device.connections,[False,True])
        self.bound(self.device,None,None)

    def test_signed_update_and_replay(self):
        self.prepare()
        self.assertFalse((self.inbox/flow.ADMIN).exists())
        folder = self.execute(True)
        self.assertEqual(self.device.connections,[True,False,True])
        self.assertEqual(self.device.writes,[api.ORIG,'p26','p28',api.TRIAL,api.ACTIVE])
        self.assertEqual(api.images(folder)['sequence'],1)
        self.assertEqual(flow.sha(folder/'p28.img'), flow.sha(self.old/flow.ROOT))
        self.assertEqual(len(api.verify(folder,self.log,self.cancel)['files']),55)
        self.assertRaises(flow.Refused,flow.authenticate,folder,self.inbox,self.signer.public_key())
        self.bound(self.device,None,None)

    def test_bad_signature(self):
        self.prepare()
        (self.inbox/'update.sig').write_bytes(bytes(64))
        self.assertRaises(flow.Refused,self.execute,True)
        self.assertFalse(self.device.connections)

    def test_tamper(self):
        self.prepare()
        (self.inbox/flow.BOOT).write_bytes(b'x')
        self.assertRaises(flow.Refused,self.execute,True)
        self.assertFalse(self.device.connections)

    def test_rollback_and_trust(self):
        self.prepare()
        f=self.new/'images.json'
        f.write_text(f.read_text().replace('6.12.122','6.12.118'))
        self.assertRaises(flow.Refused,flow.offer,self.old,self.new)
        key=self.inbox/'signer.pub'
        key.write_bytes(public(self.signer))
        self.assertRaises(flow.Refused,flow.trusted_key,key,self.inbox)

    def test_wrong_live_root(self):
        self.prepare()
        self.device.blocks['p28']=bytes(512)
        self.assertRaises(flow.Refused,self.execute,True)
        self.assertFalse(self.device.writes)

    def test_b_drift(self):
        self.device.blocks['p39']=b'changed'
        self.assertRaises(api.Stop,self.execute)
        self.assertFalse(self.device.writes)

    def test_stale_source(self):
        self.device.blocks['p27']=b'different'
        self.assertRaises(flow.Refused,self.execute)
        self.assertFalse(self.device.writes)

    def test_wrong_signer(self):
        self.prepare()
        other=Ed25519PrivateKey.generate().public_key()
        self.assertRaises(flow.Refused,flow.authenticate,self.old,self.inbox,other)

    def test_no_space(self):
        self.prepare()
        with patch.object(api.shutil,'disk_usage',return_value=type('Space',(),{'free':1})):
            self.assertRaises(flow.Refused,self.execute,True)
        self.assertFalse(self.device.connections)
        self.assertFalse((self.old/'alpha3-update').exists())

    def test_identical_writers(self):
        import ast
        shared = {'preflight', 'inactive', 'switch', 'deploy', 'finish'}
        for target in ('linux/src', 'macos/src', 'windows'):
            source = (repo/target/'engine.py').read_text(encoding='utf-8')
            tree = ast.parse(source)
            defined = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
            self.assertFalse(defined & shared, f'{target}/engine.py overrides shared writers: {defined & shared}')
            self.assertIn('core_engine.export(globals())', source)

    def test_bad_backup(self):
        (self.old/'p17.img').write_bytes(b'changed')
        self.assertRaises(api.Stop,self.execute)
        self.assertFalse(self.device.connections)

    def test_wrong_slot(self):
        self.device.state=api.ACTIVE
        self.assertRaises(api.Stop,self.execute)
        self.assertFalse(self.device.writes)

    def test_cancel(self):
        self.cancel.set()
        self.assertRaises(api.Stop,self.execute)
        self.assertFalse(self.device.connections)

    def test_corrupt_transfer(self):
        self.device.error='ram'
        self.assertRaises(api.Stop,self.execute)
        self.assertFalse(self.device.writes)

    def test_failed_readback(self):
        self.device.error='readback'
        self.assertRaises(api.Stop,self.execute)
        self.assertEqual(self.device.writes,['p26'])
        self.assertEqual(self.device.state,api.ORIG)

    def test_health_failure(self):
        self.device.error='health'
        self.assertRaises(api.Stop,self.execute)
        self.assertEqual(self.device.state,api.USED)

    def test_dashboard_failure(self):
        self.device.error='web'
        self.assertRaises(flow.Refused,self.execute)
        self.assertNotIn(api.ACTIVE,self.device.writes)

    def test_no_blind_retry(self):
        self.device.error='lost'
        self.assertRaises(TimeoutError,self.execute)
        self.assertRaises(FileExistsError,self.execute)
        self.assertEqual(self.device.writes,['p26','p28',api.TRIAL])

    def test_reject_old_target_even_with_current_kernel(self):
        path = self.old/'images.json'
        base = json.loads(path.read_bytes())
        self.assertEqual(base['kernel'], '6.12.122')
        del base['openwrt']
        for patch_fields in ({}, {'openwrt':None}, {'openwrt':'25.12.6'}, {'openwrt':'25.12.70'}):
            with self.subTest(fields=patch_fields):
                path.write_bytes(flow.canonical({**base, **patch_fields}))
                self.expected = flow.identity(self.old)
                self.assertRaises(api.Stop, self.execute)
                for write in (False, True):
                    self.assertRaisesRegex(api.Stop, 'OpenWrt', api.deploy, self.device, self.old,
                                           write, self.log, self.cancel, self.expected)
                self.assertRaises(flow.Refused, flow.offer, self.new, self.old)
        self.assertFalse(self.device.connections)
        self.assertFalse(self.device.writes)

    def test_legacy_source_and_signed_openwrt_target(self):
        path = self.old/'images.json'
        old = json.loads(path.read_bytes())
        del old['openwrt']
        path.write_bytes(flow.canonical(old))
        self.expected = flow.identity(self.old)
        self.prepare()
        release = flow.authenticate(self.old, self.inbox, self.signer.public_key())
        self.assertEqual(release['openwrt'], '25.12.7')
        result = self.execute(True)
        self.assertEqual(api.images(result)['openwrt'], '25.12.7')

    def test_refuse_valid_signature_without_release(self):
        self.prepare()
        legacy = flow.offer(self.old, self.inbox)
        del legacy['openwrt']
        raw = flow.canonical(legacy)
        (self.inbox/'update.json').write_bytes(raw)
        (self.inbox/'update.sig').write_bytes(self.signer.sign(flow.DOMAIN+raw))
        self.assertRaises(flow.Refused, self.execute, True)
        self.assertFalse(self.device.connections)
        self.assertFalse(self.device.writes)

    def test_live_release_mismatch_never_makes_trial_permanent(self):
        self.device.error = 'old-root'
        self.assertRaisesRegex(api.Stop, 'OpenWrt', self.execute)
        self.assertEqual(self.device.writes, ['p26','p28',api.TRIAL])

    def test_migrate_old_kernel_but_never_install_it(self):
        path = self.old/'images.json'
        path.write_text(path.read_text().replace('6.12.122', '6.12.118'))
        self.expected = flow.identity(self.old)
        self.assertRaises(flow.Refused, self.execute)
        self.assertFalse(self.device.connections)
        self.assertFalse(self.device.writes)
        self.prepare()
        self.device.releases = iter(['6.12.118', '6.12.122', '6.12.122'])
        result = self.execute(True)
        self.assertEqual(api.images(result)['kernel'], '6.12.122')
        self.bound(self.device, None, None)

    def test_kernel_versions(self):
        self.assertEqual(flow.parse_kernel('6.12.119'), (6, 12, 119))
        self.assertFalse(api.valid_kernel('6.12.118'))
        self.assertTrue(api.valid_kernel('6.12.122'))
        self.assertEqual(flow.parse_kernel('6.12.122'), (6, 12, 122))
        self.assertEqual(flow.parse_kernel('6.12.125'), (6, 12, 125))
        self.assertGreater(flow.parse_kernel('6.12.200'), flow.parse_kernel('6.12.122'))
        for bad in ('6.12.118', '6.12.117', '6.11.99', '6.13.0', '6.12.122-rc1', '6.12.0122', '', None, 612122):
            self.assertRaises(flow.Refused, flow.parse_kernel, bad)
        f = self.new/'images.json'
        f.write_text(f.read_text().replace('6.12.122', '6.12.125'))
        self.assertEqual(flow.offer(self.old, self.new)['kernel'], '6.12.125')
        old_meta = self.old/'images.json'
        old_meta.write_text(old_meta.read_text().replace('6.12.122', '6.12.126'))
        self.assertRaises(flow.Refused, flow.offer, self.old, self.new)

    def test_ntfs_acl_private(self):
        user = 'S-1-5-21-1-2-3-1001'
        strict = f'User {user}\r\nAllow S-1-5-18\r\nAllow S-1-5-32-544\r\nAllow {user}\r\n'
        self.assertTrue(flow.ntfs_acl_private(strict))
        # tempfile and mkdir(0o700) use OWNER RIGHTS on recent Python versions.
        self.assertTrue(flow.ntfs_acl_private(f'User {user}\nAllow S-1-3-4\nDeny S-1-1-0\n'))
        # Everyone, Users, Authenticated Users, Anonymous, Guests, Domain Users, another account
        for sid in ('S-1-1-0', 'S-1-5-32-545', 'S-1-5-11', 'S-1-5-7', 'S-1-5-32-546',
                    'S-1-5-21-1-2-3-513', 'S-1-5-21-1-2-3-1002'):
            self.assertFalse(flow.ntfs_acl_private(strict+f'Allow {sid}\n'), sid)
        for bad in ('', f'User {user}\n', f'Allow {user}\n', strict+'VORDEFINIERT\\Benutzer\n',
                    f'User {user}\nDeny S-1-1-0\n', strict+'User S-1-1-0\nAllow S-1-1-0\n'):
            self.assertFalse(flow.ntfs_acl_private(bad), bad)

        def result(text, code=0):
            return type('Res', (), {'returncode': code, 'stdout': text.encode()})()
        with patch.object(flow.os, 'name', 'nt'):
            with patch.object(flow.subprocess, 'run', return_value=result(strict)) as run:
                flow.check_private_permissions(self.old)
            self.assertEqual(run.call_args.kwargs['env']['ULTRAWRT_ACL_PATH'], str(self.old))
            self.assertNotIn(str(self.old), ' '.join(run.call_args.args[0]))
            for res in (result(strict+'Allow S-1-1-0\n'), result(strict, 1), result('\xe9')):
                with patch.object(flow.subprocess, 'run', return_value=res):
                    self.assertRaises(flow.Refused, flow.check_private_permissions, self.old)
            with patch.object(flow.subprocess, 'run', side_effect=OSError):
                self.assertRaises(flow.Refused, flow.check_private_permissions, self.old)

    @unittest.skipUnless(flow.os.name == 'nt', 'Real NTFS permissions need Windows')
    def test_ntfs_acl_windows(self):
        box = self.root/"acl 'test' $x"
        box.mkdir(mode=0o700)
        icacls = str(Path(flow.os.environ['SystemRoot'])/'System32/icacls.exe')

        def acl(*args):
            flow.subprocess.run([icacls, str(box), *args], check=True, capture_output=True)
        me = flow.subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], check=True,
                                 capture_output=True).stdout.decode('ascii', 'replace').split('"')[3]
        acl('/inheritance:r', '/grant:r', '*'+me+':(OI)(CI)F')
        flow.check_private_permissions(box)
        for sid in ('S-1-1-0', 'S-1-5-32-545', 'S-1-5-11'):
            acl('/grant', '*'+sid+':(OI)(CI)R')
            self.assertRaises(flow.Refused, flow.check_private_permissions, box)
            acl('/remove', '*'+sid)
        flow.check_private_permissions(box)

    def test_encrypted_admin_key(self):
        admin = Ed25519PrivateKey.generate()
        phrase = 'slot-a-passphrase-fixture'
        (self.old/flow.ADMIN).write_bytes(
            admin.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.OpenSSH,
                                ser.BestAvailableEncryption(phrase.encode('utf-8'))))
        (self.old/(flow.ADMIN+'.pub')).write_bytes(public(admin))
        self.assertRaises(flow.Refused, flow.admin_check, self.old)
        self.assertRaises(flow.Refused, flow.admin_check, self.old, 'wrong-phrase')
        flow.admin_check(self.old, phrase)
        seen = []
        @contextmanager
        def connect_capture(engine, folder, ip, idx, a, pw, pin, wait=False, key_pass=None):
            seen.append((a, key_pass))
            with self.device.connect(engine, folder, ip, idx, a, pw, pin, wait=wait) as dev:
                yield dev
        result = flow.transaction(api, self.old, 'fixture', 1, 'dummy', 'pin', self.expected,
                                  self.log, self.cancel, connect=connect_capture, key_pass=phrase)
        self.assertEqual(result, self.old)
        self.assertEqual(seen, [(False, None), (True, phrase)])


if __name__=='__main__':
    unittest.main()
