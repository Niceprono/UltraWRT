# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the whole private release protocol without a network or a modem."""
import io
import json
import os
from pathlib import Path
import ssl
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_alpha3 as bench
from desktop import github_update as gh
from desktop import alpha3 as flow


class Response(io.BytesIO):
    def __init__(self, body=b'', status=200, **headers):
        super().__init__(body)
        self.status = status
        self.getheader = headers.get


class Release(unittest.TestCase):
    def setUp(self):
        self.fixture = f = bench.Transaction('test_signed_update_and_replay')
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.prepare()
        self.repo = 'lab/updates'
        self.base = '/repos/'+self.repo
        self.output = f.root/'export'
        self.folder = f.root/'incoming'
        self.folder.mkdir(mode=0o700)
        self.aes = f.root/'aes.key'
        self.aes.write_bytes(os.urandom(32))
        self.aes.chmod(0o600)
        self.tag = gh.seal(f.old, f.inbox, self.output, self.repo, f.signer, self.aes)
        self.assertEqual(self.tag, 'ultrawrt-a-1')
        self.assertEqual({x.name for x in self.output.iterdir()}, {gh.MANIFEST, gh.SIG, gh.DATA})
        self.files = {i:(self.output/name).read_bytes()
                      for i,name in enumerate((gh.MANIFEST, gh.SIG, gh.DATA), 1)}
        self.info = dict(full_name=self.repo, private=True)
        self.release = dict(tag_name=self.tag, draft=False, prerelease=False, assets=[
            dict(id=i, name=name, size=len(self.files[i]), state='uploaded', url='https://invalid.local/')
            for i,name in enumerate((gh.MANIFEST, gh.SIG, gh.DATA), 1)])
        self.redirect = 'https://release-assets.githubusercontent.com/download?q=1'
        self.calls = []
        fake = patch.object(gh.http.client, 'HTTPSConnection', side_effect=self.connect)
        fake.start()
        self.addCleanup(fake.stop)
        self.args = dict(current=f.old, folder=self.folder, repo=self.repo, access='fixture_access',
                         key=f.signer.public_key(), keyfile=self.aes, expected=f.expected,
                         log=f.log, cancel=f.cancel)

    def connect(self, host, timeout, context):
        self.assertIn(host, gh.CDN | {gh.API})
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreater(timeout, 0)
        outer = self

        class Connection:
            def request(self, method, path, headers):
                outer.assertEqual(method, 'GET')
                outer.calls.append((host, path))
                if host == gh.API:
                    outer.assertEqual(headers['Authorization'], 'Bearer fixture_access')
                else:
                    outer.assertNotIn('Authorization', headers)
                self.path = path

            def getresponse(self):
                return outer.response(host, self.path)

            def close(self):
                pass
        return Connection()

    def response(self, host, path):
        if host in gh.CDN:
            self.assertEqual(path, '/download?q=1')
            return Response(self.files[3])
        if path == self.base:
            return Response(json.dumps(self.info).encode())
        if path == self.base+'/releases/tags/'+self.tag:
            if self.release is None:
                return Response(status=404)
            return Response(json.dumps(self.release).encode())
        self.assertTrue(path.startswith(self.base+'/releases/assets/'))
        number = int(path.rsplit('/',1)[1])
        if number == 3 and self.redirect:
            return Response(status=302, Location=self.redirect)
        return Response(self.files[number])

    def reject(self):
        with self.assertRaises(flow.Refused):
            gh.download(**self.args)
        self.assertFalse(list(self.folder.iterdir()))
        self.assertFalse(self.fixture.device.connections)
        self.assertFalse(self.fixture.device.writes)

    def resign(self, **changes):
        meta = json.loads(self.files[1])
        meta.update(changes)
        self.files[1] = flow.canonical(meta)
        self.release['assets'][0]['size'] = len(self.files[1])
        self.files[2] = self.fixture.signer.sign(gh.DOMAIN+self.files[1])

    def test_verified_then_separately_armed(self):
        f = self.fixture
        folder = gh.download(**self.args)
        self.assertEqual(folder, self.folder/self.tag)
        self.assertFalse(f.device.connections)
        self.assertFalse(f.device.writes)
        self.assertFalse((folder/flow.ADMIN).exists())
        for name, _ in gh.layout():
            self.assertEqual(flow.sha(folder/name), flow.sha(f.inbox/name))
        f.inbox = folder
        active = f.execute(True)
        api = bench.api
        self.assertEqual(f.device.writes, [api.ORIG, 'p26', 'p28', api.TRIAL, api.ACTIVE])
        f.bound(f.device, None, None)
        self.assertEqual(api.images(active)['sequence'], 1)
        self.assertRaises(flow.Refused, flow.authenticate, active, folder, self.args['key'])

    def test_direct_and_duplicate(self):
        self.redirect = None
        folder = gh.download(**self.args)
        before = flow.sha(folder/flow.ROOT)
        self.calls.clear()
        self.assertRaises(flow.Refused, gh.download, **self.args)
        self.assertFalse(self.calls)
        self.assertEqual(before, flow.sha(folder/flow.ROOT))

    def test_no_next_tag(self):
        self.release = None
        self.assertIsNone(gh.download(**self.args))
        self.assertEqual(len(self.calls), 2)
        self.assertFalse(list(self.folder.iterdir()))

    def test_public_or_renamed_repo(self):
        for info in (dict(private=False, full_name=self.repo),dict(private=True, full_name='other/repo')):
            self.info = info
            self.reject()
        self.assertEqual(len(self.calls), 2)

    def test_draft_prerelease_wrong_tag(self):
        for field in ('draft','prerelease','tag_name'):
            old = self.release[field]
            self.release[field] = True
            self.reject()
            self.release[field] = old

    def test_bad_repo_path(self):
        for repo in ('https://github.com/a/b', 'a/..', 'a/b?redirect', 'a/b\n', 'a/b/c'):
            self.args['repo'] = repo
            self.reject()
        self.assertFalse(self.calls)

    def test_signature_before_large_transfer(self):
        self.files[2] = bytes(64)
        self.reject()
        self.assertEqual(len(self.calls), 4)

    def test_wrong_signed_destination_version_or_lengths(self):
        original = self.files[1]
        for change in (dict(slot='B'), dict(repo='lab/other'), dict(sequence=2), dict(sequence=0),
                       dict(target='different'), dict(sizes=[2**42]*7),dict(extra=True)):
            self.files[1] = original
            self.resign(**change)
            self.reject()
        self.assertFalse(any(p.endswith('/assets/3') for _,p in self.calls))

    def test_redirect_scope(self):
        for target in ('http://objects.githubusercontent.com/file', 'https://api.github.com/file',
                       'https://objects.githubusercontent.com.fake/file', 'https://@objects.githubusercontent.com/file',
                       'https://127.0.0.1/test', '//objects.githubusercontent.com/test'):
            self.redirect = target
            self.reject()
        self.assertTrue(all(h == gh.API for h,_ in self.calls))

    def test_truncated_oversized_corrupted(self):
        raw = self.files[3]
        for data in (raw[:-1],raw+b'x',bytes(len(raw))):
            self.files[3] = data
            self.reject()

    def test_wrong_aes(self):
        self.aes.write_bytes(os.urandom(32))
        self.reject()

    def test_inner_signature_rechecked(self):
        # An approved outer envelope cannot bypass the device-specific signature.
        original = gh.extract
        def corrupt(src, dest, *args):
            original(src, dest, *args)
            (dest/'update.sig').write_bytes(bytes(64))
        with patch.object(gh,'extract',side_effect=corrupt):
            self.reject()

    def test_changed_installation(self):
        f = self.fixture
        path = f.old/'images.json'
        path.write_bytes(path.read_bytes()+b'\n')
        self.reject()
        self.assertFalse(self.calls)
        self.args['expected'] = flow.identity(f.old)
        self.reject()

    def test_cancel_mid_transfer(self):
        def stop(title, value):
            if value > 10:
                self.fixture.cancel.set()
        self.args['log'] = stop
        self.reject()
        self.assertTrue(self.fixture.cancel.is_set())

    def test_not_enough_space(self):
        with patch.object(gh.shutil,'disk_usage',return_value=type('Disk',(),{'free':1})):
            self.reject()
        self.assertEqual(len(self.calls),4)

    def test_duplicate_asset(self):
        self.release['assets'].append(self.release['assets'][0])
        self.reject()

    def test_http_error_sanitized(self):
        with patch.object(self,'response',return_value=Response(b'fixture_access',403)):
            with self.assertRaises(flow.Refused) as caught:
                gh.download(**self.args)
            self.assertNotIn('fixture_access',str(caught.exception))
            self.assertIn('403',str(caught.exception))

    def test_local_storage(self):
        self.args['keyfile'] = self.folder/'aes.key'
        self.assertRaises(flow.Refused, gh.download, **self.args)
        if os.name != 'nt':
            self.folder.chmod(0o755)
            self.args['keyfile'] = self.aes
            self.reject()
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()
