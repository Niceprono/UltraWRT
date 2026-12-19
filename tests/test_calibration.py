# SPDX-License-Identifier: GPL-2.0-only
"""Exercise Desktop on synthetic E2P pairs. No transport or real device files."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

root = Path(__file__).resolve().parents[1]
backend = {'darwin':'macos/src', 'win32':'windows'}.get(sys.platform, 'linux/src')
sys.path[:0] = [str(root), str(root / backend)]
from main import QApplication, Window
from PySide6.QtWidgets import QPushButton
import engine
from desktop import core_engine as core
from desktop.alpha3 import Refused

app = QApplication.instance() or QApplication([])


def fixture(n):
    return b'\x15\x79' + (bytes([n]) + b'\0') * 65535


class Router:
    def __init__(self):
        self.t = Mock()
        self.t.get_remote_server_key.return_value.asbytes.return_value = b'local ssh fixture'
        self.guard = Mock(return_value=core.ACTIVE)
        self.data = [fixture(2), fixture(5)]
        self.reads = []
        self.snapshots = 0
        self.change = False

    def run(self, cmd, *, binary=False):
        if cmd == core._E2P_PREFLIGHT:
            self.snapshots += 1
            if self.change and self.snapshots == 2:
                self.data[0] = fixture(7)
            return '\n'.join(hashlib.sha256(b).hexdigest() + '  -' for b in self.data)
        for i, suffix in enumerate(['2g', '5g']):
            path = '/mnt/vendor/nvcfg/e2p-' + suffix
            if binary and cmd == f'test -f {path} && test ! -L {path} && head -c 131073 {path}':
                self.reads.append(suffix)
                return self.data[i]
        raise AssertionError('Unexpected device command')


class Calibration(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name)
        self.dest = self.base / 'wifi.nosync'
        self.router = Router()
        self.w = Window()
        self.addCleanup(self.w.close)

    def backup(self):
        engine.backup_calibration(self.router, self.dest, self.w.secure_backup_folder)

    def test_roundtrip(self):
        self.backup()
        self.assertEqual(self.router.reads, ['2g', '5g'])
        self.assertEqual(self.router.guard.call_count, 2)
        self.router.guard.assert_called_with(True)
        self.assertEqual({p.name for p in self.dest.iterdir()}, {'e2p-2g.bin', 'e2p-5g.bin', 'calibration.json'})
        record = json.loads((self.dest / 'calibration.json').read_bytes())
        self.assertEqual(record['files']['e2p-5g.bin']['pci_domain'], '0000')
        self.assertEqual(record['files']['e2p-2g.bin']['pci_domain'], '0001')
        self.assertEqual((self.dest / 'e2p-2g.bin').read_bytes(), fixture(2))
        engine.verify_calibration(self.dest)
        with self.assertRaises(core.Stop):
            engine.verify_calibration(self.dest, 'other')
        with self.assertRaises(FileExistsError):
            self.backup()
        engine.verify_calibration(self.dest)

    def test_tamper_or_swap(self):
        self.backup()
        path = self.dest / 'e2p-2g.bin'
        for data in [fixture(9), fixture(5), fixture(2)[:-1]]:
            path.write_bytes(data)
            with self.assertRaises(core.Stop):
                engine.verify_calibration(self.dest)
        path.write_bytes(fixture(2))
        (self.dest / 'calibration.json').write_text('{"files":{"../outside":{}}}')
        with self.assertRaises(core.Stop):
            engine.verify_calibration(self.dest)

    def test_reject_invalid_pairs(self):
        for data in [b'', fixture(2)[:3776], fixture(2)+b'\0', b'AB'+fixture(2)[2:],
                     b'\x15\x79'+bytes(131070), fixture(5)]:
            self.router.data[0] = data
            with self.assertRaises(core.Stop):
                self.backup()
            self.assertFalse(self.dest.exists())

    def test_slot_change_and_disconnect(self):
        for exc in [core.Stop('wrong board'), [core.ACTIVE,core.USED]]:
            self.router.guard.side_effect = exc
            with self.assertRaises(core.Stop):
                self.backup()
            self.assertFalse(self.dest.exists())
        self.router.guard.side_effect = None
        self.router.run = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            self.backup()
        self.assertFalse(self.dest.exists())

    def test_remote_change(self):
        self.router.change = True
        with self.assertRaises(core.Stop):
            self.backup()
        self.assertFalse(self.dest.exists())

    def test_failed_local_verification(self):
        with patch.object(core, 'verify_calibration', side_effect=core.Stop('readback failure')):
            with self.assertRaises(core.Stop):
                self.backup()
        self.assertFalse(self.dest.exists())

    @unittest.skipIf(os.name == 'nt', 'POSIX permissions and symlink semantics')
    def test_permissions_and_symlink(self):
        self.backup()
        path = self.dest / 'e2p-5g.bin'
        path.chmod(0o644)
        with self.assertRaises(Refused):
            engine.verify_calibration(self.dest)
        saved = path.rename(self.base / 'elsewhere')
        saved.chmod(0o600)
        path.symlink_to(saved)
        with self.assertRaises(core.Stop):
            engine.verify_calibration(self.dest)

    @unittest.skipIf(os.name == 'nt', 'POSIX device-side script')
    def test_remote_checks(self):
        for x in ['vendor/nvcfg','sys/39','sys/40','sys/41']:
            (self.base / x).mkdir(parents=True)
        for no in ('39','40','41'):
            (self.base / 'sys' / no / 'ro').write_text('1')
        (self.base / 'OK').touch()
        for n in [2,5]:
            (self.base / 'vendor/nvcfg' / f'e2p-{n}g').write_bytes(fixture(n))
        script = core._E2P_PREFLIGHT.replace('/proc/mounts','./mounts').replace('/tmp/telstra/OK','./OK')
        script = script.replace('/sys/class/block/mmcblk0p','./sys/').replace('/mnt/vendor','./vendor')
        # Preserve the mount target in the synthetic mount table.
        (self.base / 'mounts').write_text('telstra-data ./vendor tmpfs rw 0 0\n')
        def run():
            return subprocess.run(['sh','-c',script], cwd=self.base, capture_output=True, text=True)
        self.assertEqual(run().stdout.strip(),self.router.run(core._E2P_PREFLIGHT))
        (self.base / 'sys/40/ro').write_text('0')
        self.assertNotEqual(run().returncode,0)
        (self.base / 'sys/40/ro').write_text('1')
        path = self.base / 'vendor/nvcfg/e2p-2g'
        saved = path.rename(self.base / 'external')
        path.symlink_to(saved)
        self.assertNotEqual(run().returncode,0)

    def test_qt_selected_device_and_offline_check(self):
        w = self.w
        w.path.setText(str(self.base))
        w.nic.addItem('Test',9)
        w.nic.setCurrentIndex(0)
        w.host.setEditText('test')
        w.start = Mock()
        button = next(b for b in w.findChildren(QPushButton) if 'Sauvegarder le Wi-Fi' in b.text())
        w.mode.setCurrentIndex(0)
        button.click()
        w.start.assert_not_called()
        w.mode.setCurrentIndex(1)
        button.click()
        work, done, op = w.start.call_args.args
        self.assertEqual(op,'calibration')
        with patch('engine.auth',return_value=self.router.t) as auth, patch('engine.Device',return_value=self.router):
            done(work(Mock()))
        self.assertIs(auth.call_args.args[3], True)
        self.router.t.close.assert_called_once()
        self.assertEqual(w.path.text(),str(self.base))
        backup = next(self.base.glob('UltraWRT-WiFi-*.nosync'))
        with patch('desktop.window.QFileDialog.getExistingDirectory',return_value=str(backup)), \
                patch('engine.auth',side_effect=AssertionError('Offline only')):
            w.check_calibration()
            check, finish = w.start.call_args.args
            finish(check(Mock()))
        self.assertIn('conformes',w.status.text())


if __name__ == '__main__':
    unittest.main()
