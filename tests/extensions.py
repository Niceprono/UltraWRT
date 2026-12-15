# SPDX-License-Identifier: GPL-2.0-only
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]/'integration/extensions/ultra-extensions'


class Extensions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        (self.path/'tool').write_text(TOOL.read_text().replace('/proc/', './'))
        (self.path/'device-tree').mkdir()
        (self.path/'device-tree/compatible').write_bytes(b'mediatek,mt6890\0telstra,meteor2\0')
        (self.path/'cmdline').write_text('bootslot=a root=/dev/mmcblk0p28')
        apk = self.path/'apk'
        apk.write_text('#!/bin/sh\necho "$*" >>calls\necho luci-proto-wireguard\n')
        apk.chmod(0o700)

    def run_tool(self, *args, ok=False):
        proc = subprocess.run(['sh','tool',*args], cwd=self.path, stdin=subprocess.DEVNULL,
                              env={'PATH': str(self.path)+':/bin:/usr/bin'}, text=True, capture_output=True)
        self.assertEqual(proc.returncode==0, ok, proc.stderr)
        return proc.stdout

    def test_inventory(self):
        out = self.run_tool('list',ok=True)
        self.assertIn('wireguard\tinstalled',out)
        self.assertIn('ddns\tabsent',out)
        self.assertEqual(len(out.splitlines()),8)
        self.assertEqual((self.path/'calls').read_text().strip(), '--no-network info')

    def test_refuse(self):
        for name in ('sms','../p','--allow-untrusted','$(id)','ddns\nadd',''):
            self.run_tool('plan','add',name)
        self.run_tool('plan','del','wireguard')
        self.run_tool('apply','add','ddns')
        self.run_tool('apply','add','ddns','--confirm','more')
        (self.path/'cmdline').write_text('bootslot=b root=/dev/mmcblk0p41')
        self.run_tool('plan','add','ddns')
        self.assertFalse((self.path/'calls').exists())

    def test_never_apply_headless(self):
        self.run_tool('plan','add','ddns',ok=True)
        self.run_tool('apply','del','doh','--confirm')
        self.run_tool('apply','add','sqm','--confirm')
        self.assertEqual((self.path/'calls').read_text().splitlines(),
                         ['add --simulate luci-app-ddns','del --simulate luci-app-https-dns-proxy',
                          'add --simulate luci-app-sqm'])


if __name__ == '__main__':
    unittest.main()
