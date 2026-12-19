# SPDX-License-Identifier: GPL-2.0-only
"""Offline exercise of the actual Shield list validator with a fake curl."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'integration/shield/ultra-shield-lists'
BASE = 'https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/'


class Lists(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.output = self.d / 'new'
        self.old = self.d / 'live'
        self.old.write_text('live data\n')
        self.calls = self.d / 'calls'
        curl = self.d / 'curl'
        curl.write_text(r'''#!/bin/sh
set -eu
echo "$*" >>calls
while [ "$#" -gt 1 ]; do
    if [ "$1" = -o ]; then out=$2; fi
    shift
done
f=${1##*/}
cp "${f%-onlydomains.txt}" "$out"
printf '%s' "$HTTP"
exit "$RESULT"
''')
        curl.chmod(0o700)
        if 'BUSYBOX' in os.environ:
            for program in ('sh', 'awk', 'ln', 'wc', 'tr', 'sort', 'mktemp', 'rm'):
                (self.d / program).symlink_to(Path(os.environ['BUSYBOX']).resolve())

    def invoke(self, profile='standard', *, ok=False, output=None, http='200', result='0'):
        proc = subprocess.run(['sh', SCRIPT, profile, output or self.output], cwd=self.d,
                              timeout=20, capture_output=True, text=True,
                              env={'PATH': str(self.d) + ':/usr/bin:/bin', 'HTTP': http, 'RESULT': result})
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        if not ok:
            self.assertFalse(self.output.exists())
        self.assertEqual(self.old.read_text(), 'live data\n')
        return proc.stderr

    def source(self, name, title, count):
        rows = (f"# Title: HaGeZi's {title} - fixture\n# Number of entries: {count}\n"
                'T.WEB.EXAMPLE.NET\n' +
                ''.join(f'{name}{i}.example.net\n' for i in range(count - 1)))
        (self.d / name).write_text(rows)

    def test_profiles_and_fetch_limits(self):
        self.source('light', 'Multi LIGHT', 30000)
        self.source('multi', 'Multi NORMAL', 60000)
        self.source('nsfw', 'NSFW', 30000)
        for profile, names, count in [('standard', ['light'], 30000),
                                      ('strict', ['multi'], 60000),
                                      ('family', ['light', 'nsfw'], 59999)]:
            with self.subTest(profile=profile):
                self.invoke(profile, ok=True)
                calls = self.calls.read_text().splitlines()
                self.assertEqual([row.split()[-1] for row in calls],
                                 [BASE + n + '-onlydomains.txt' for n in names])
                for row in calls:
                    self.assertTrue(row.startswith('-q -fs --proto =https --connect-timeout 7 '
                                                  '--max-time 20 --max-filesize 6291456 -o '))
                    self.assertNotIn('-L', row)
                    self.assertNotIn('-k', row)
                data = self.output.read_text().splitlines()
                self.assertEqual(len(data), count)
                self.assertEqual(data, sorted(set(data)))
                self.assertIn('t.web.example.net', data)
                self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
                self.calls.unlink()
                self.output.unlink()

    def test_invalid_inputs_do_not_fetch(self):
        for profile in ('', 'other', '-L', 'light', 'family\n', '$(id)', '../live'):
            self.invoke(profile)
        link = self.d / 'link'
        link.symlink_to(self.d / 'missing')
        for path in (self.old, link, self.d, '../live', '/etc/shield', '/tmp/../live'):
            self.invoke(output=path)
        self.assertFalse(self.calls.exists())

    def test_network_status_and_size(self):
        self.source('light', 'Multi LIGHT', 30000)
        self.assertIn('download', self.invoke(result='28'))
        for status in ('000', '206', '301', '404'):
            self.assertIn('status', self.invoke(http=status))
        with (self.d / 'light').open('wb') as f:
            f.truncate(6291457)
        self.assertIn('size', self.invoke())

    def test_reject_malformed_and_partial_lists(self):
        src = self.d / 'light'
        header = b"# Title: HaGeZi's Multi LIGHT - fixture\n# Number of entries: 30000\n"
        for bad in (b'<!doctype html>\n', b'# ignored\n', header + b'ok.example.net\n',
                    header.replace(b'30000', b'250001'), header.replace(b'30000', b'29999')):
            src.write_bytes(bad)
            self.assertIn('format', self.invoke())
        self.source('light', 'Multi LIGHT', 30000)
        valid = src.read_bytes()
        src.write_bytes(valid[:-1])
        self.assertIn('format', self.invoke())
        for bad in (b'127.0.0.1', b'bad.example.net/status', b'*.example.net', b'bad..name',
                    b'-label.example.net', b'bad-.net', b'router.lan', b'local.arpa',
                    b'raw.githubusercontent.com', b'openwrt.org', b'org', b'X'*64 + b'.org',
                    b'deny.com,allow.net', b'bad.example.net\x00', b'conf-file=/tmp/bad'):
            with self.subTest(domain=bad):
                src.write_bytes(valid.replace(b'T.WEB.EXAMPLE.NET', bad))
                self.invoke()
        src.write_bytes(valid.replace(b'T.WEB.EXAMPLE.NET', b'LIGHT0.example.net'))
        self.assertIn('duplicate', self.invoke())

    def test_no_partial_family_update(self):
        self.source('light', 'Multi LIGHT', 30000)
        self.source('nsfw', 'Multi NORMAL', 30000)
        self.assertIn('format', self.invoke('family'))
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)


if __name__ == '__main__':
    unittest.main()
