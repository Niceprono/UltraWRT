# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic policy tests, plus optional Docker round trip on a dummy SquashFS."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

repo = Path(__file__).resolve().parents[2]
script = repo / 'integration/durcir-rootfs.sh'
policy = script.read_text().split("<<'POLICY'\n")[1].split('\nPOLICY\n')[0]
upstream = Path(os.environ.get('ULTRAWRT_UPSTREAM', repo.parent / 'telstra-5g-modem-2'))
firewall = 'etc/config/firewall'
zones = 'etc/uci-defaults/90-telstra-mobile'
acl = 'usr/share/rpcd/acl.d/luci-app-telstra-cell.json'
rpc = 'usr/libexec/rpcd/telstra-cell'
web = 'etc/config/uhttpd'


def fixture(root):
    def put(name, data):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
    put('etc/passwd', 'root:x:0:0:root:/root:/bin/ash\n')
    put('etc/shadow', 'root::0:0:99999:7:::\n')
    put('etc/config/dropbear', 'config dropbear main\n')
    put('etc/config/luci', 'config core main\n')
    put('etc/config/upnpd', 'config upnpd config\noption enabled 0\n')
    put('etc/config/rpcd', "config rpcd\nconfig login\noption username root\noption password '$p$root'\n")
    put(web, """config uhttpd main
list 'listen_http' '[::]:80'
list listen_https '0.0.0.0:443'
option no_ubusauth '1'
option ubus_cors '1'
option cgi_prefix '/cgi-bin'
config cert defaults
option days 397
""")
    mobile = repo / 'integration/mobile'
    put('usr/share/rpcd/acl.d/ultra-radio.json', (mobile/'ultra-radio.json').read_text())
    put('usr/libexec/rpcd/ultra-radio', (mobile/'ultra-radio').read_text())
    put('usr/share/rpcd/acl.d/ultra-inbox.json', (repo/'integration/inbox/ultra-inbox.json').read_text())
    slots = repo / 'integration/slots'
    put('usr/share/rpcd/acl.d/ultra-slots.json', (slots/'ultra-slots.json').read_text())
    put('usr/libexec/rpcd/ultra-slots', (slots/'ultra-slots').read_text())
    shield = repo / 'integration/shield'
    put('usr/share/rpcd/acl.d/ultra-shield.json', (shield/'ultra-shield.json').read_text())
    put('usr/libexec/rpcd/ultra-shield', (shield/'shield.rpc').read_text())
    put(acl, (repo / 'integration/racine' / acl).read_text())
    put(rpc, (repo / 'integration/racine' / rpc).read_text())
    (root / 'etc/rc.d').mkdir()
    for svc in ('19dropbear', '19firewall', '50uhttpd', '94miniupnpd'):
        put('etc/init.d/' + svc[2:], '#!/bin/sh\n')
        (root / 'etc/rc.d' / ('S' + svc)).symlink_to('../init.d/' + svc[2:])
    put(firewall, 'test firewall')
    put(zones, 'test zones')


class Policy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # macOS maps /var to /private/var. Match the canonical path used by resolve().
        self.root = Path(temp.name).resolve()
        fixture(self.root)
        # Only replace the two file pins with the hashes of synthetic fixtures.
        self.program = policy
        for name in (firewall, zones):
            pin = self.program.split("'" + name + "': '")[1].split("'")[0]
            self.program = self.program.replace(pin, hashlib.sha256((self.root / name).read_bytes()).hexdigest())

    def validate(self, expected=True):
        result = subprocess.run([sys.executable, '-I', '-', self.root], text=True, input=self.program,
                                capture_output=True)
        self.assertEqual(result.returncode == 0, expected, result.stderr)

    def test_local_only(self):
        self.validate()
        data = (self.root / web).read_text()
        self.assertEqual(data.count('listen_'), 1)
        self.assertIn("list listen_http '127.0.0.1:80'", data)
        self.assertIn("option no_ubusauth '0'", data)
        self.assertIn("option ubus_cors '0'", data)
        self.assertIn('cgi_prefix', data)
        self.assertFalse(list((self.root / 'etc/rc.d').glob('*miniupnpd')))

    def test_rejections(self):
        for name, content in (
            ('etc/passwd', 'other:x:0:0:other:/root:/bin/ash\n'),
            ('etc/shadow', 'root::\n'),
            (web, 'config uhttpd other\n'),
            (web, 'option key data; list listen_http 0.0.0.0:80\n'),
            (firewall, '# drift'), (zones, '# drift'),
            ('etc/config/upnpd', 'option enabled 1\n'),
            ('etc/config/rpcd', 'config login\n'),
            (rpc, "list) echo '{}'; exit 0 ;;\n"),
        ):
            with self.subTest(name=name):
                path = self.root / name
                initial = path.read_text()
                path.write_text(initial + content)
                self.validate(False)
                path.write_text(initial)
        for name in ('telnetd', 'modem_webapi', 'wfa_dut', 'atcid', 'aqrd', 'telstra-phy', 'S19telstra-phy', 'wapp', 'tailscaled', 'authorized_keys'):
            with self.subTest(name=name):
                path = self.root / name
                path.touch()
                self.validate(False)
                path.unlink()

    def test_inbox_privileges(self):
        path = self.root/'usr/share/rpcd/acl.d/ultra-inbox.json'
        path.write_text(path.read_text().replace('"inbox"', '"inbox","status"'))
        self.validate(False)

    def test_slot_privileges(self):
        path = self.root/'usr/share/rpcd/acl.d/ultra-slots.json'
        path.write_text(path.read_text().replace('"read"', '"write"'))
        self.validate(False)

    def test_shield_privileges(self):
        acl_path = self.root/'usr/share/rpcd/acl.d/ultra-shield.json'
        acl_path.write_text(acl_path.read_text().replace('["status"]','["status","submit"]'))
        self.validate(False)

    def test_trial_acl(self):
        path=self.root/'usr/share/rpcd/acl.d/ultra-radio.json'
        path.write_text(path.read_text().replace('["trial", "wifi"]','["trial", "wifi", "exec"]'))
        self.validate(False)

    def test_wrong_acl(self):
        path = self.root / acl
        path.write_text(path.read_text().replace('"status"', '"status","reconnect"'))
        self.validate(False)

    def test_link(self):
        path = self.root / web
        path.unlink()
        path.symlink_to('dropbear')
        self.validate(False)

    def test_keys(self):
        base = self.root / 'dummy.img'
        with base.open('wb') as f:
            f.truncate(268435456)
        public = self.root / 'admin.pub'
        for data in ('', 'not a key', ('ssh-ed25519 ' + 'A' * 68 + '\n') * 2):
            public.write_text(data)
            process = subprocess.run(['bash', script, base, self.root/'out.img'], capture_output=True,
                                     env={**os.environ, 'ADMIN_PUB': str(public), 'SLOTA_HOST_PUB': str(self.root/'host')})
            self.assertNotEqual(process.returncode, 0)
            self.assertIn(b'ADMIN_PUB', process.stderr)


@unittest.skipUnless(os.environ.get('UW_DOCKER_TEST'), 'Set UW_DOCKER_TEST to a disposable container')
class DockerTest(unittest.TestCase):
    def test_image(self):
        # Private disposable container, pinned external sources. No firmware, real keys or router.
        container = os.environ['UW_DOCKER_TEST']
        def run(*args):
            return subprocess.run(args, check=True, stdout=subprocess.PIPE).stdout
        def execute(*args):
            return run('docker', 'exec', container, *args)
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)
            root = dest / 'root'
            fixture(root)
            refs = (upstream / 'finalize.sh').read_text()
            (root / firewall).write_text(refs.split("cat > etc/config/firewall <<'E'\n")[1].split('\nE\n')[0] + '\n')
            (root / zones).write_bytes((upstream / 'openwrt612/files' / zones).read_bytes())
            modules = root / 'lib/modules/test'
            modules.mkdir(parents=True)
            for name in ('mt76','mt76-connac-lib','mt7915e'):
                (modules / (name + '.ko')).write_text('~Module signature appended~\n')
            builder = upstream / 'make-full-image.sh'
            self.assertEqual(hashlib.sha256(builder.read_bytes()).hexdigest(),
                             '4ad20a271535f06f21786339152aae60559399'
                             '1323092dcbef19e79e8c8855ea')
            run('docker', 'cp', builder, container+':/exp/make-full-image.sh')
            run('docker', 'cp', root, container+':/b/mock')
            execute('bash', '/exp/make-full-image.sh', '/b/mock', '/b/mock.img')
            run('docker', 'cp', container+':/b/mock.img', dest/'original.img')
            run('ssh-keygen', '-q', '-t', 'ed25519', '-C', 'private-comment', '-N', '', '-f', dest/'test')
            subprocess.run(['bash', script, dest/'original.img', dest/'out.img'], check=True,
                           env={**os.environ, 'BUILD_CONTAINER': container, 'ADMIN_PUB': str(dest/'test.pub'),
                                'SLOTA_HOST_PUB': str(dest/'known_hosts')}, stdout=subprocess.PIPE)
            run('docker', 'cp', dest/'out.img', container+':/b/out.img')
            def read(name):
                return execute('unsquashfs', '-cat', '/b/out.img', name)
            self.assertEqual(read('etc/dropbear/authorized_keys').split(), (dest/'test.pub').read_bytes().split()[:2])
            self.assertIn(b"root:*:", read('etc/shadow'))
            self.assertIn(b"RemotePortForward 'off'", read('etc/config/dropbear'))
            self.assertIn(b"listen_http '127.0.0.1:80'", read(web))


if __name__ == '__main__':
    unittest.main()
