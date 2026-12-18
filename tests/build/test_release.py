# SPDX-License-Identifier: GPL-2.0-only
"""No network, no real keys. Synthetic CMS-signed payloads, not a bootable kit."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / 'tools/release/bundle.py'
spec = importlib.util.spec_from_file_location('bundle', SCRIPT)
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


class BundleTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.kit = root / 'kit'
        self.kit.mkdir()
        for name in bundle.INPUTS:
            (self.kit / name).write_bytes(b'fixture')
        payload = b'Linux version 6.12.122 (test)\0vermagic=6.12.122 SMP\0'
        (self.kit / 'Image').write_bytes(payload)
        (self.kit / 'config').write_text(
            '# Linux/arm64 6.12.122 Kernel Configuration\n'
            'CONFIG_MODULE_SIG_FORCE=y\nCONFIG_EXTRA_FIRMWARE=""\n'
            'CONFIG_MT7915E=m\nCONFIG_INITRAMFS_SOURCE=""\n')
        self.cert = self.kit / 'module-cert.pem'
        run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256',
            '-nodes', '-days', '1', '-subj', '/CN=Test', '-keyout', root / 'test.key', '-out', self.cert)
        run('openssl', 'cms', '-sign', '-in', self.kit / 'Image', '-binary', '-signer', self.cert,
            '-inkey', root / 'test.key', '-noattr', '-nocerts', '-outform', 'DER', '-out', root / 'sig')
        cms = (root / 'sig').read_bytes()
        for name in bundle.MODULES:
            (self.kit / name).write_bytes(
                payload + cms + bytes([0, 0, 2, 0, 0, 0, 0, 0]) +
                len(cms).to_bytes(4, 'big') + b'~Module signature appended~\n')
        self.key = root / 'signer'
        run('ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'ephemeral', '-f', self.key)
        self.trust = root / 'allowed_signers'
        self.trust.write_text('ultrawrt ' + (root / 'signer.pub').read_text())
        self.revision = '1' * 40
        pin = patch.object(bundle, 'PIN', bundle.digest(self.kit / bundle.LINUX))
        pin.start()
        self.addCleanup(pin.stop)

    def test_signature_and_tamper(self):
        bundle.prepare(self.kit, self.revision)
        self.assertFalse(json.loads((self.kit / 'manifest.json').read_text())['flashable'])
        self.assertEqual(len(json.loads((self.kit / 'sbom.cdx.json').read_text())['components']), 3)
        bundle.sign(self.kit, self.key)
        bundle.verify(self.kit, self.trust)
        (self.kit / 'Image').write_bytes(b'modified')
        with self.assertRaisesRegex(ValueError, 'digest'):
            bundle.verify(self.kit, self.trust)
        (self.kit / bundle.SUMS).write_bytes(bundle.checksums(self.kit))
        with self.assertRaises(subprocess.CalledProcessError):
            bundle.verify(self.kit, self.trust)

    def test_wrong_board_with_recomputed_checksums(self):
        bundle.prepare(self.kit, self.revision)
        path = self.kit / 'manifest.json'
        path.write_text(path.read_text().replace('telstra,meteor2', 'other'))
        (self.kit / bundle.SUMS).write_bytes(bundle.checksums(self.kit))
        with self.assertRaisesRegex(ValueError, 'manifest'):
            bundle.sign(self.kit, self.key)

    def test_extra_or_link(self):
        extra = self.kit / 'boot.img'
        extra.write_bytes(b'private')
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            bundle.prepare(self.kit, self.revision)
        extra.unlink()
        (self.kit / 'Image').unlink()
        (self.kit / 'Image').symlink_to(self.key)
        with self.assertRaisesRegex(ValueError, 'regular'):
            bundle.prepare(self.kit, self.revision)

    def test_kernel_security_floor_and_mixed_outputs(self):
        with patch.object(bundle, 'VERSION', '6.12.118'):
            self.assertRaisesRegex(ValueError, 'CVE-2026-139281', bundle.validate_output,
                                   self.kit, flat=True)
        for name in ('Image', 'config', *bundle.MODULES):
            path = self.kit / name
            original = path.read_bytes()
            for bad in (b'6.12.118', b'6.12.1220', b'6.12.122-rc1', b''):
                with self.subTest(name=name, bad=bad):
                    path.write_bytes(original.replace(b'6.12.122', bad))
                    self.assertRaisesRegex(ValueError, 'version', bundle.validate_output,
                                           self.kit, flat=True)
            path.write_bytes(original)

    def test_pinned_desktop_paths(self):
        root = SCRIPT.parents[2]
        self.assertEqual(bundle.VERSION, '6.12.122')
        self.assertEqual(json.loads((root/'integration/references.json').read_text())['noyau'],
                         bundle.VERSION)
        for desktop in ('windows','macos/src','linux/src'):
            script = (root/desktop/'resources/build.sh').read_text()
            self.assertNotIn('6.12.118', script)
            self.assertNotIn('owrt15', script)
            self.assertIn('integration/kernel/build-local.sh', script)
            self.assertLess(script.index('bundle.py" check-output'), script.index('bash build.sh setup'))

    def test_module_and_source(self):
        module = self.kit / 'mt76.ko'
        module.write_bytes(b'X' + module.read_bytes()[1:])
        with self.assertRaises(subprocess.CalledProcessError):
            bundle.verify_module(module, self.cert)
        module.write_bytes(b'unsigned')
        with self.assertRaisesRegex(ValueError, 'signature'):
            bundle.verify_module(module, self.cert)
        (self.kit / bundle.LINUX).write_bytes(b'untrusted')
        with self.assertRaisesRegex(ValueError, 'Linux'):
            bundle.prepare(self.kit, self.revision)

    def test_stage(self):
        target = self.kit.parent / 'openwrt'
        bundle.prepare(self.kit, self.revision)
        bundle.sign(self.kit, self.key)
        with self.assertRaisesRegex(ValueError, 'signed revision'):
            bundle.stage(self.kit, self.trust, target, '0'*40)
        self.assertFalse(target.exists())
        bundle.stage(self.kit, self.trust, target, self.revision)
        bundle.inventory(target / 'modules', bundle.MODULES)
        self.assertEqual((target / 'Image').read_bytes(), (self.kit / 'Image').read_bytes())
        with self.assertRaises(FileExistsError):
            bundle.stage(self.kit, self.trust, target)

    def test_desktop_rejects_unsigned_before_build(self):
        bundle.prepare(self.kit, self.revision)
        root = SCRIPT.parents[2]
        home = self.kit.parent
        # Never invoke Docker. Cleanup calls are allowed, all others leave a marker.
        fake = home / 'docker'
        fake.write_text('#!/bin/sh\ncase "$1" in rm|volume|image) exit 0 ;; esac\ntouch "$HOME/started"\nexit 1\n')
        fake.chmod(0o700)
        for desktop in ('windows','macos/src','linux/src'):
            with self.subTest(desktop=desktop):
                proc = subprocess.run(['bash', root / desktop / 'resources/build.sh',
                                       home, home, root, self.kit, self.trust, self.revision],
                                      env={'PATH':str(home)+':'+os.environ['PATH'],'HOME':str(home)},
                                      capture_output=True)
                self.assertNotEqual(proc.returncode,0)
                self.assertIn(b'unexpected or missing file', proc.stderr)
                self.assertFalse((home/'started').exists())
                self.assertFalse(list(home.glob('ultrawrt.*')))

    def test_unsigned_or_wrong_signer(self):
        bundle.prepare(self.kit, self.revision)
        with self.assertRaises(ValueError):
            bundle.verify(self.kit, self.trust)
        bundle.sign(self.kit, self.key)
        self.trust.write_text(self.trust.read_text().replace('ultrawrt ', 'other '))
        with self.assertRaises(subprocess.CalledProcessError):
            bundle.verify(self.kit, self.trust)


if __name__ == '__main__':
    unittest.main()
