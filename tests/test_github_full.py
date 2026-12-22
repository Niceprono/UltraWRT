# SPDX-License-Identifier: GPL-2.0-only
"""Optional full-size offline signing and download test. Allow 2 GiB of scratch space."""
import json
import os
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import alpha3 as flow
from desktop import github_update as gh


def public(key):
    return key.public_key().public_bytes(ser.Encoding.OpenSSH, ser.PublicFormat.OpenSSH)


class FullSize(unittest.TestCase):
    def test_operator_cli_to_verified_inbox(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        old, build, inbox, assets = [root/n for n in ('old','build','inbox','assets')]
        inbox.mkdir(mode=0o700)
        admin, signer = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        phrase = os.urandom(16).hex()
        signing = root/'sign.key'
        signing.write_bytes(signer.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,
                                                 ser.BestAvailableEncryption(phrase.encode())))
        aes = root/'delivery.key'
        aes.write_bytes(os.urandom(32))
        aes.chmod(0o600)
        for i, folder in enumerate([old, build], 1):
            folder.mkdir(mode=0o700)
            (folder/flow.ADMIN).write_bytes(admin.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,
                                                                ser.NoEncryption()))
            (folder/(flow.ADMIN+'.pub')).write_bytes(public(admin))
            (folder/flow.HOST).write_bytes(b'ultrawrt-a '+public(Ed25519PrivateKey.generate()))
            with (folder/flow.BOOT).open('xb') as f:
                f.write(b'ANDROID!'+bytes([i]))
                f.truncate(32*flow.MiB)
            with (folder/flow.ROOT).open('xb') as f:
                header = bytearray(96)
                header[:4] = b'hsqs'
                struct.pack_into('<H',header,28,4)
                struct.pack_into('<Q',header,40,4096)
                f.write(header+bytes([i]))
                f.truncate(256*flow.MiB)
            meta = {name:flow.sha(folder/name) for name in (flow.BOOT,flow.ROOT)}
            meta.update(host=flow.sha(folder/flow.HOST), kernel=flow.KERNELS[-1], openwrt='25.12.7', sequence=4)
            (folder/'images.json').write_bytes(flow.canonical(meta))
        argv = ['sign_update',str(old),str(build),str(assets),str(signing),'--github','lab/test','--aes',str(aes)]
        with patch.object(sys,'argv',argv), patch('getpass.getpass',return_value=phrase):
            runpy.run_module('desktop.sign_update',run_name='__main__')
        self.assertEqual(json.loads((assets/gh.MANIFEST).read_bytes())['tag'], 'ultrawrt-a-5')
        self.assertGreater((assets/gh.DATA).stat().st_size, 288*flow.MiB)
        self.assertFalse(any(x.name.startswith('tmp') for x in root.iterdir()))

        def serve(files, name, limit, sink=None):
            if sink is None:
                return (assets/name).read_bytes()
            self.assertEqual((assets/name).stat().st_size, limit)
            with (assets/name).open('rb') as f:
                while block := f.read(gh.CHUNK):
                    sink(block, f.tell())

        with patch('socket.getaddrinfo',side_effect=AssertionError('No network')), \
                patch.object(gh.GitHub, 'release', return_value=[]) as release, \
                patch.object(gh.GitHub, 'asset', side_effect=serve):
            result = gh.download(old, inbox, 'lab/test', 'fixture_access', signer.public_key(),
                                 aes, flow.identity(old), lambda *args:None, threading.Event())
            release.assert_called_once_with('ultrawrt-a-5')
        for name in (flow.BOOT,flow.ROOT):
            self.assertEqual(flow.sha(result/name),flow.sha(build/name))
        self.assertFalse((result/flow.ADMIN).exists())
        self.assertEqual(flow.authenticate(old,result,signer.public_key())['sequence'],5)


if __name__ == '__main__':
    unittest.main()
