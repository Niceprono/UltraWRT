# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests. Optionally run with UW_BUSYBOX and/or UW_DNSMASQ set."""
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
import unittest

TOOL = Path(__file__).resolve().parents[1] / 'integration/shield/ultra-shield-stats'


def blocked(serial, name):
    return f'Dec 18 13:00:00 dnsmasq[25]: {serial} 192.0.2.7/30001 config {name} is NXDOMAIN\n'


class Statistics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.rules = self.base/'rules.conf'
        self.rules.write_text('local=/ad.test/\nserver=/allow.ad.test/#\nlocal=/blocked.allow.ad.test/\n')
        self.log = self.base/'logs/queries.log'
        self.log.parent.mkdir(mode=0o700)
        self.log.touch(mode=0o600)
        self.script = self.base/'stats.sh'
        self.shell = ['sh']
        self.now = 1800000000
        stub = self.base/'bin'
        stub.mkdir()
        if os.environ.get('UW_BUSYBOX'):
            self.shell = [os.environ['UW_BUSYBOX'], 'ash']
            for cmd in ('ls', 'mkdir', 'mv', 'rm', 'rmdir', 'tail', 'awk'):
                (stub/cmd).symlink_to(self.shell[0])
        self.script.write_text(TOOL.read_text()
                               .replace('/tmp/ultrawrt-shield', str(self.base))
                               .replace('/var/run/dnsmasq/ultra-shield', str(self.log.parent))
                               .replace('$(date +%s)', '$UW_TEST_TIME')
                               .replace('owner=0', f'owner={os.getuid()}')
                               .replace('PATH=/usr', f'PATH={stub}:/usr'))

    def call(self, action, ok=True):
        proc = subprocess.run([*self.shell, self.script, action], capture_output=True, text=True,
                              env={**os.environ, 'UW_TEST_TIME': str(self.now)}, timeout=10)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout

    def snapshot(self):
        return json.loads(self.call('json'))

    def test_policy_privacy_and_purge(self):
        self.assertIsNone(self.snapshot())
        self.log.write_text(blocked(1, 'Ad.Test') + blocked(1, 'Ad.Test') +
                            blocked(2, 'token.sub.ad.test') + blocked(3, 'x.allow.ad.test') +
                            blocked(4, 'allow.ad.test') + blocked(5, 'blocked.allow.ad.test') +
                            blocked(6, 'other.test') + blocked(7, 'notad.test') +
                            blocked(8, 'fake".ad.test') + blocked(9, 'ad.test').replace('config', 'reply') +
                            blocked(10, 'ad.test').replace('NXDOMAIN', 'NODATA') +
                            blocked(11, 'ad.test').replace('192.0.2.7', '2001:db8::7'))
        self.call('collect')
        self.assertEqual(self.log.read_bytes(), b'')
        value = self.snapshot()
        self.assertEqual(value['total'], 4)
        self.assertEqual(value['top'], [['ad.test', 3], ['blocked.allow.ad.test', 1]])
        self.assertEqual(value['hourly'], [0]*23+[4])
        self.assertEqual(value['daily'], [0]*29+[4])
        self.call('collect')
        self.assertEqual(self.snapshot(), value)
        state = (self.base/'stats/current').read_text()
        for key in ['192.0.2', '2001:db8', 'token', 'other.test', 'NXDOMAIN']:
            self.assertNotIn(key, state)
        self.log.write_text(blocked(12, 'ad.test'))
        self.call('reset')
        self.assertIsNone(self.snapshot())
        self.assertFalse((self.base/'stats/current').exists())
        self.assertEqual(self.log.read_bytes(), b'')

    def test_utc_windows_and_limit(self):
        self.log.write_text(blocked(1, 'ad.test') + ('#'*524288) + '\n' + blocked(2, 'ad.test'))
        self.call('collect')
        self.now += 3600
        self.log.write_text(blocked(3, 'ad.test'))
        self.call('collect')
        self.assertEqual(self.snapshot()['hourly'][-2:], [1, 1])
        self.now += 86400
        self.assertEqual(sum(self.snapshot()['hourly']), 0)
        self.assertEqual(self.snapshot()['daily'][-2:], [2, 0])
        self.now += 30*86400
        self.call('collect')
        self.assertEqual(sum(self.snapshot()['daily']), 0)
        self.assertEqual(self.snapshot()['total'], 2)

    def test_top_bound(self):
        self.rules.write_text(''.join(f'local=/ad{i}.test/\n' for i in range(2049)))
        self.log.write_text(''.join(blocked(i, f'ad{i}.test') for i in range(2049)))
        self.call('collect')
        self.assertEqual(self.snapshot()['total'], 2049)
        self.assertEqual(self.snapshot()['top'], [])
        self.assertLess((self.base/'stats/current').stat().st_size, 128)

    def test_log_must_be_private_and_regular(self):
        self.log.write_text('sensitive')
        self.log.parent.chmod(0o755)
        self.call('collect', ok=False)
        self.assertEqual(self.log.read_text(), 'sensitive')
        self.log.parent.chmod(0o700)
        self.log.unlink()
        self.log.symlink_to(self.rules)
        self.call('collect', ok=False)
        self.call('reset', ok=False)
        self.log.unlink()
        os.link(self.rules, self.log)
        self.call('collect', ok=False)
        self.assertTrue(self.rules.read_text().startswith('local=/ad.test/'))
        self.assertIsNone(self.snapshot())

    @unittest.skipUnless(os.environ.get('UW_DNSMASQ'), 'optional loopback dnsmasq')
    def test_real_local_dnsmasq(self):
        # No LAN binding, resolver or upstream connection. Both A and AAAA.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.bind(('127.0.0.1', 0))
            port = client.getsockname()[1]
        proc = subprocess.Popen([os.environ['UW_DNSMASQ'], '--pid-file=', '--keep-in-foreground',
                                 '--no-resolv', '--no-hosts', '--bind-interfaces', '--listen-address=127.0.0.1',
                                 f'--port={port}', f'--conf-file={self.rules}', '--log-queries=extra',
                                 f'--log-facility={self.log}'])
        try:
            for _ in range(50):
                if 'cleared cache' in self.log.read_text():
                    break
                self.assertIsNone(proc.poll(), 'dnsmasq failed to start')
                time.sleep(0.02)
            for domain, typ, expected in [('ad.test', 1, 3), ('sub.ad.test', 28, 3), ('allow.ad.test', 1, 5)]:
                labels = b''.join(bytes([len(p)])+p.encode() for p in domain.split('.'))
                query = struct.pack('!6H', 42, 256, 1, 0, 0, 0) + labels + b'\0' + struct.pack('!2H', typ, 1)
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                    client.settimeout(1)
                    client.sendto(query, ('127.0.0.1', port))
                    self.assertEqual(client.recv(512)[3] & 15, expected)
            self.call('collect')
            self.assertEqual(self.snapshot()['top'], [['ad.test', 2]])
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
