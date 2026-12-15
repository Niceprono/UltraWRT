# SPDX-License-Identifier: GPL-2.0-only
"""Qt session lifecycle with synthetic keys and no transport."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

root = Path(__file__).resolve().parents[1]
backend = {'darwin':'macos/src', 'win32':'windows'}.get(sys.platform, 'linux/src')
sys.path[:0]=[str(root), str(root/backend)]
from main import QApplication, Window, STYLE
from desktop import alpha3

app = QApplication.instance() or QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(STYLE)


class Session(unittest.TestCase):
    def setUp(self):
        p=patch('engine.ssh',side_effect=AssertionError('No network'))
        p.start()
        self.addCleanup(p.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.folder, self.inbox = base/'old',base/'inbox'
        for path in [self.folder,self.inbox]:
            path.mkdir(mode=0o700)
        (self.folder/'images.json').write_text('{}')
        (self.folder/'backup.json').write_text(json.dumps(dict(pin='sample')))
        key=base/'trusted.pub'
        key.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(ser.Encoding.OpenSSH,ser.PublicFormat.OpenSSH))
        self.w=w=Window()
        self.addCleanup(w.close)
        w.start=Mock()
        w.go(6)
        w.path.setText(str(self.folder))
        w.nic.addItem('Test',9)
        w.nic.setCurrentIndex(0)
        w.host.setEditText('test')
        w.mode.setCurrentIndex(1)
        self.panel=a=w.assistant
        a.mode.setCurrentIndex(1)
        a.inbox.setText(str(self.inbox))
        a.trust.setText(str(key))
        a.b_password_field.setText('sample')

    def arm(self):
        self.assertFalse(self.panel.run.isEnabled())
        self.panel.consent.setChecked(True)
        self.panel.run.click()
        self.assertTrue(self.panel.timer.isActive())
        self.w.start.assert_not_called()

    def test_leave(self):
        self.arm()
        self.w.go(0)
        self.assertFalse(self.panel.timer.isActive())
        self.assertFalse(self.panel.b_password_field.text())
        self.assertIsNone(self.panel.request)

    def test_deadline(self):
        self.arm()
        self.panel.until=time.monotonic()-1
        (self.inbox/'update.sig').touch()
        self.panel.poll()
        self.w.start.assert_not_called()
        self.assertFalse(self.panel.timer.isActive())

    def test_changed_transport(self):
        self.arm()
        self.w.host.setEditText('different')
        self.assertIsNone(self.panel.request)
        self.assertFalse(self.panel.run.isEnabled())

    def test_one_shot(self):
        self.arm()
        (self.inbox/'update.sig').touch()
        self.panel.poll()
        self.panel.poll()
        self.w.start.assert_called_once()
        self.assertFalse(self.panel.timer.isActive())
        self.assertIsNone(self.panel.request)
        self.assertFalse(self.panel.run.isEnabled())

    def test_target_b(self):
        self.w.target.setCurrentIndex(1)
        self.panel.consent.setChecked(True)
        self.assertFalse(self.panel.run.isEnabled())
        self.panel.begin()
        self.w.start.assert_not_called()

    def test_install(self):
        self.w.mode.setCurrentIndex(0)
        self.panel.mode.setCurrentIndex(0)
        self.w.confirmed='sample'
        self.w.trust.setChecked(True)
        self.w.pw.setText('sample')
        self.panel.consent.setChecked(True)
        self.panel.run.click()
        self.w.start.assert_called_once()
        self.assertFalse(self.w.pw.text())
        self.assertFalse(self.panel.timer.isActive())

    def test_language_reset(self):
        self.arm()
        self.w.language()
        self.assertFalse(self.panel.timer.isActive())
        self.assertFalse(self.w.assistant.run.isEnabled())
        self.assertEqual(self.w.stack.currentIndex(),6)

    def github(self):
        a = self.panel
        a.mode.setCurrentIndex(2)
        a.repo.setText('lab/updates')
        a.access.setText('fixture_access')
        a.aes.setText(str(self.folder.parent/'dummy.key'))
        self.w.cancel = threading.Event()
        self.w.start.side_effect = lambda fn, done, op: done(fn(Mock()))
        self.assertFalse(a.consent.isChecked())
        self.assertFalse(a.run.isEnabled())
        self.assertFalse(a.timer.isActive())

    @patch('desktop.assistant_ui.github.download')
    def test_watch_stages_without_arming(self, download):
        a = self.panel
        self.github()
        result = self.inbox/'ultrawrt-a-1'
        download.side_effect = [None, result]
        a.fetch_btn.click()
        self.assertTrue(a.watch.isActive())
        self.assertFalse(a.access.text())
        self.assertFalse(a.timer.isActive())
        a.watch.timeout.emit()
        self.assertEqual(download.call_count, 2)
        self.assertEqual(self.w.start.call_count, 2)
        self.assertEqual(a.inbox.text(), str(result))
        self.assertEqual(a.mode.currentIndex(), 1)
        self.assertFalse(a.run.isEnabled())
        self.assertFalse(a.consent.isChecked())
        self.assertIsNone(a.pending)
        self.assertFalse(a.watch.isActive())
        self.assertFalse(a.b_password_field.text())

    @patch('desktop.assistant_ui.github.download', return_value=None)
    def test_watch_disarms_on_leave(self, download):
        self.github()
        self.panel.fetch_btn.click()
        self.w.go(0)
        self.assertIsNone(self.panel.pending)
        self.assertFalse(self.panel.watch.isActive())
        self.assertFalse(self.panel.access.text())
        download.assert_called_once()

    @patch('desktop.assistant_ui.github.download', return_value=None)
    def test_watch_expires(self, download):
        self.github()
        self.panel.fetch_btn.click()
        self.panel.watch_until = 0
        self.panel.fetch()
        self.assertFalse(self.panel.watch.isActive())
        self.assertIsNone(self.panel.pending)
        download.assert_called_once()

    @patch('desktop.assistant_ui.github.download', side_effect=alpha3.Refused('invalid'))
    def test_watch_no_retry_after_error(self, download):
        self.github()
        with self.assertRaises(alpha3.Refused):
            self.panel.fetch()
        self.assertIsNone(self.panel.pending)
        self.assertFalse(self.panel.watch.isActive())
        self.assertFalse(self.panel.access.text())
        self.assertFalse(self.panel.timer.isActive())
        download.assert_called_once()


if __name__=='__main__':
    unittest.main()
