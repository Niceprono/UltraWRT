# SPDX-License-Identifier: GPL-2.0-only
"""Private fake root, no router, package install, network access or credentials."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'integration/shield/ultra-adguard'
# Syntactically shaped input only, never used to authenticate.
HASH = '$2b$12$' + 'A' * 53


class Advanced(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / 'etc/adguardhome/adguardhome.yaml'
        for d in ('proc/device-tree', 'proc/net', 'usr/bin', 'etc/init.d'):
            (self.root / d).mkdir(parents=True)
        for net in ('tcp', 'tcp6', 'udp', 'udp6'):
            (self.root / 'proc/net' / net).touch()
        self.write('proc/cmdline', 'bootslot=a root=/dev/mmcblk0p28')
        self.write('proc/device-tree/compatible', 'mediatek,mt6890\0telstra,meteor2\0')
        self.write('etc/passwd', 'adguardhome:x:853:853:::')
        code = SCRIPT.read_text().replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin', 'PATH=./usr/bin:/bin:/usr/bin')
        for path in ('/proc/', '/etc/', '/usr/bin/AdGuardHome'):
            code = code.replace(path, '.' + path)
        # BusyBox may prefer its own applets to the fixture directory.
        code = code.replace('nslookup -type', './usr/bin/nslookup -type').replace('sleep 1', './usr/bin/sleep 1')
        self.write('tool', code)
        self.program('usr/bin/sleep', ':')
        self.program('usr/bin/nslookup', """[ "$*" = '-type=A -timeout=1 -retry=1 health.ultrawrt.test 127.0.0.1:5354' ] || exit 3
echo 'Address: 192.0.2.5'
""")
        self.program('usr/bin/uci', """case "$3" in
*.config_file) echo ./etc/adguardhome/adguardhome.yaml;;
*.user|*.group) echo adguardhome;;
*) exit 1;;
esac
""")

    def write(self, path, data):
        (self.root / path).write_text(data)

    def program(self, name, code):
        self.write(name, '#!/bin/sh\n' + code + '\n')
        (self.root / name).chmod(0o700)

    def run_agh(self, *args, data='', ok=True):
        result = subprocess.run([os.getenv('ULTRA_TEST_SH', 'sh'), 'tool', *args], cwd=self.root,
                                input=data, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        self.assertNotIn(HASH, result.stdout + result.stderr)
        return result.stdout.strip()

    def setup_config(self):
        self.run_agh('setup', 'quad9', '--confirm', data=HASH + '\n')

    def installed(self):
        self.setup_config()
        self.program('usr/bin/AdGuardHome', ':')
        self.program('etc/init.d/adguardhome', """case "$1" in
running) test -f running;;
start) touch running;;
stop) rm -f running;;
enable) touch enabled;;
disable) rm -f enabled;;
*) exit 1;;
esac""")
        self.write('proc/net/tcp', '0: 0100007F:0BB8 0 0A 0 0 0 853\n1: 0100007F:14EA 0 0A 0 0 0 853\n')
        self.write('proc/net/udp', '0: 0100007F:14EA 0 07 0 0 0 853\n')

    def test_first_install(self):
        self.assertEqual(self.run_agh('status'), 'absent')
        self.run_agh('ready', ok=False)
        self.setup_config()
        config = self.config.read_text()
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        for field in ('schema_version: 35', 'address: 127.0.0.1:3000', 'port: 5354',
                      'https://dns.quad9.net/dns-query', HASH, 'querylog:\n  enabled: false'):
            self.assertIn(field, config)
        self.run_agh('setup', 'cloudflare', '--confirm', data=HASH + '\n', ok=False)
        self.assertEqual(self.config.read_text(), config)

    def test_reject(self):
        for data in ('', 'weak', HASH[:-1], HASH[:-1] + "'", HASH.replace('12', '31')):
            self.run_agh('setup', 'quad9', '--confirm', data=data + '\n', ok=False)
        self.run_agh('setup', 'cloudflare', data=HASH + '\n', ok=False)
        self.run_agh('setup', 'foo;touch mark', '--confirm', data=HASH + '\n', ok=False)
        self.assertFalse((self.root / 'mark').exists())
        self.write('proc/cmdline', 'bootslot=b root=/dev/mmcblk0p41')
        self.run_agh('setup', 'quad9', '--confirm', data=HASH + '\n', ok=False)
        self.assertFalse(self.config.exists())

    def test_runtime(self):
        self.installed()
        self.assertEqual(self.run_agh('status'), 'stopped')
        self.assertEqual(self.run_agh('start', '--confirm'), 'ready')
        self.assertTrue((self.root / 'enabled').exists())
        self.assertEqual(self.run_agh('ready'), '')
        self.program('usr/bin/nslookup', 'echo "Address: 192.0.2.50"')
        self.run_agh('ready', ok=False)
        self.run_agh('stop', '--confirm')
        self.assertFalse((self.root / 'enabled').exists())
        self.assertFalse((self.root / 'running').exists())

    def test_refuse_exposed_listener_and_bad_config(self):
        self.installed()
        self.write('proc/net/tcp6', '0: 00000000000000000000000000000000:0BB8 0 0A 0 0 0 853\n')
        self.run_agh('start', '--confirm', ok=False)
        self.assertFalse((self.root / 'running').exists())
        self.write('proc/net/tcp6', '')
        self.config.write_text(self.config.read_text().replace('127.0.0.1', '0.0.0.0'))
        self.run_agh('start', '--confirm', ok=False)
        self.assertFalse((self.root / 'running').exists())
        (self.root / 'running').touch()
        self.assertEqual(self.run_agh('status'), 'unsafe')
        self.run_agh('ready', ok=False)
        self.run_agh('stop', '--confirm')


if __name__ == '__main__':
    unittest.main()
