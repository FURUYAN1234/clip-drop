from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from package_windows import validate_layout


class DistributionLayout(TestCase):
    def test_package_contains_no_updater_or_other_executables(self):
        good = {'CLIP Drop.exe', '_internal/node.exe', '_internal/base_library.zip'}
        validate_layout(good)
        for extra in ('CheckUpdate.exe', 'app-1.0.1/CLIP Drop.exe', 'active-version.txt',
                      'app-1.0.1/data.txt', 'readme-update.txt', 'a.bat', 'a.vbs', 'a.msi', 'a.lnk',
                      'a.hta', 'a.jar', 'a.wsf',
                      '_internal/extra.EXE', 'CLIP DROP.EXE', 'other.cmd', 'test.ps1'):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                validate_layout(good | {extra})
        with self.assertRaises(ValueError):
            validate_layout({'CLIP Drop.exe'})
        with self.assertRaises(ValueError):
            validate_layout({'_internal/node.exe'})


import hashlib
import tempfile
import time
import zipfile
import manual_update as u


class ButtonUpdates(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Windows runners may expose TEMP via an 8.3 alias. Resolve it like the real EXE.
        self.parent = Path(tmp.name).resolve(strict=True)
        self.root = self.parent / u.NAME
        self.zip = self.parent / 'release.zip'
        self.tag = 'v1.0.3'
        self.files = {u.EXE: b'new', '_internal/node.exe': b'node', 'version.txt': b'v1.0.3',
                      'mcp/server.mjs': b'js'}
        self.asset = dict(name='CLIP-Drop-v1.0.3-win-x64.zip', state='uploaded',
                          browser_download_url=f'https://github.com/{u.REPO}/releases/download/'
                                               'v1.0.3/CLIP-Drop-v1.0.3-win-x64.zip')
        self.meta = dict(tag_name=self.tag, draft=False, prerelease=False, assets=[self.asset])
        self.package()
        self.root.mkdir()
        (self.root / u.EXE).write_bytes(b'old')
        (self.root / '_internal').mkdir()
        (self.root / '_internal/node.exe').write_bytes(b'node')
        (self.root / 'SHA256SUMS.txt').write_bytes(b'old manifest')
        self.app = Mock(active=0, updating=False, key_dialog=None)
        self.app.is_api_connected.return_value = True
        self.waiting = []
        self.app.root.after.side_effect = lambda ms, fn: self.waiting.append(fn)

    def package(self):
        with zipfile.ZipFile(self.zip, 'w') as z:
            sums = ''
            for name, data in self.files.items():
                z.writestr('CLIP Drop/' + name, data)
                sums += hashlib.sha256(data).hexdigest() + '  ' + name + '\n'
            z.writestr('CLIP Drop/SHA256SUMS.txt', sums)
        self.asset.update(size=self.zip.stat().st_size, digest='sha256:' + u.sha(self.zip))
        self.release = u.parse_release(self.meta, 'v1.0.2')

    def pump(self):
        end = time.monotonic() + 4
        while self.waiting:
            self.waiting.pop(0)()
            time.sleep(.005)
            self.assertLess(time.monotonic(), end)

    def test_unconnected_busy_and_duplicate(self):
        with patch.object(u, 'latest') as find:
            for connected, active, updating in [(False, 0, False), (True, 1, False), (True, 0, True)]:
                self.app.is_api_connected.return_value = connected
                self.app.active, self.app.updating = active, updating
                u.check_update(self.app, 'v1.0.2')
                self.pump()
            find.assert_not_called()

    def test_no_update_or_refuse_no_download_no_exit(self):
        for result in [None, self.release]:
            with patch.object(u, 'latest', return_value=result), patch.object(u, 'prepare') as prepare, \
                    patch('tkinter.messagebox.askyesno', return_value=False) as ask:
                u.check_update(self.app, 'v1.0.2')
                self.pump()
                self.assertEqual(ask.call_count, int(result is not None))
                if result:
                    self.assertIn('v1.0.2 から v1.0.3 にアップデートしますか', ask.call_args.args[1])
                prepare.assert_not_called()
                self.app.root.destroy.assert_not_called()
                self.assertFalse(self.app.updating)

    def test_approved_waits_for_prepared_child(self):
        import sys
        for fails in (True, False):
            stage = self.parent / str(fails)
            stage.mkdir()
            (stage / ('error' if fails else 'ready')).touch()
            with patch.object(u, 'latest', return_value=self.release), \
                    patch.object(u, 'valid_install', return_value=True), \
                    patch.object(sys, 'frozen', True, create=True), \
                    patch.object(u, 'other_users', return_value=False), patch.object(u, 'prepare', return_value=stage), \
                    patch.object(u, 'open_app') as start, \
                    patch('tkinter.messagebox.askyesno', return_value=True):
                u.check_update(self.app, 'v1.0.2')
                self.pump()
                start.assert_called_once_with(stage / u.NAME, '--install-update')
                self.assertEqual((stage / 'proceed').exists(), not fails)
                self.assertEqual(self.app.root.destroy.called, not fails)

    def test_metadata_strict(self):
        for tag in ['v1.0.0', 'v1.0.1', 'v1.0.2']:
            self.assertIsNone(u.parse_release(dict(self.meta, tag_name=tag), 'v1.0.2'))
        for changes in [dict(prerelease=True), dict(draft=True), dict(tag_name='v1.0.10'),
                        dict(assets=[]), dict(assets=[self.asset]*2)]:
            with self.assertRaises(ValueError):
                u.parse_release(dict(self.meta, **changes), 'v1.0.2')
        for changes in [dict(browser_download_url='https://example.com/a'), dict(size=0),
                        dict(digest='wrong'), dict(state='pending')]:
            with self.assertRaises(ValueError):
                u.parse_release(dict(self.meta, assets=[dict(self.asset, **changes)]), 'v1.0.2')

    def test_bad_digest_or_invalid_archive(self):
        stage = self.parent / 'scratch'
        self.zip.write_bytes(b'bad')
        with self.assertRaises(ValueError):
            u.unpack(self.zip, self.release, stage)
        for path in ['../outside', 'bad:stream', 'CON', 'bad\\path', 'clip DROP.exe', 'a./x']:
            deltas = self.files.copy()
            self.files[path] = b'test'
            self.package()
            if '\\' in path:
                # zipfile converts backslashes on Windows. Exercise the raw member name.
                self.zip.write_bytes(self.zip.read_bytes().replace(b'bad/path', b'bad\\path'))
                self.asset.update(digest='sha256:' + u.sha(self.zip))
                self.release = u.parse_release(self.meta, 'v1.0.2')
            with self.assertRaises(ValueError):
                u.unpack(self.zip, self.release, stage)
            self.files = deltas
        self.assertFalse(stage.exists())

    def test_switch_and_rollback(self):
        for fail in (True, False):
            stage = self.parent / str(fail)
            u.unpack(self.zip, self.release, stage)
            (stage / u.NAME).rename(stage / 'install')
            (stage / 'started').touch()
            with patch.object(u, 'open_app', side_effect=OSError if fail else None):
                if fail:
                    with self.assertRaises(OSError):
                        u.switch(self.root, stage, self.tag)
                    self.assertEqual((self.root / u.EXE).read_bytes(), b'old')
                else:
                    u.switch(self.root, stage, self.tag)
                    self.assertEqual((self.root / u.EXE).read_bytes(), b'new')
                    self.assertEqual((stage / 'previous' / u.EXE).read_bytes(), b'old')


    def test_in_use_stops_before_exit_or_download(self):
        import sys
        with patch.object(u, 'latest', return_value=self.release), \
                patch.object(u, 'valid_install', return_value=True), \
                patch.object(sys, 'frozen', True, create=True), \
                patch.object(u, 'other_users', return_value=True), \
                patch.object(u, 'prepare') as prepare, \
                patch('tkinter.messagebox.askyesno', return_value=True):
            u.check_update(self.app, 'v1.0.2')
            self.pump()
            prepare.assert_not_called()
            self.app.root.destroy.assert_not_called()

    def test_atomic_handoff(self):
        stage = self.parent
        u.signal_exit(stage)
        self.assertEqual((stage / 'proceed').read_text('ascii'), str(u.os.getpid()))
        self.assertFalse((stage / 'proceed.tmp').exists())

    def test_unexpected_redirect(self):
        for url in ['https://github.example/f', 'http://release-assets.githubusercontent.com/f']:
            with self.assertRaises(ValueError):
                u.AssetRedirect().redirect_request(None, None, 302, 'redirect', {}, url)

    def test_timeout_restores_original(self):
        stage = self.parent / 'timeout'
        u.unpack(self.zip, self.release, stage)
        (stage / u.NAME).rename(stage / 'install')
        with patch.object(u, 'open_app'), patch.object(u, 'wait_for', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                u.switch(self.root, stage, self.tag)
        self.assertEqual((self.root / u.EXE).read_bytes(), b'old')

class DocumentationFilesTests(TestCase):
    def test_readme_assets_and_setup_links(self):
        from package_windows import readme_files
        md = '![選択](assets/panel-selection.png) <img src="assets/buttons/download-stable.svg"> [設定](docs/api-setup-ja.md)'
        self.assertEqual(set(readme_files(md)), {
            'assets/panel-selection.png', 'assets/buttons/download-stable.svg',
            'docs/api-setup-ja.md', 'assets/api.png', 'docs/CLIP-Drop-manual.pdf'})
        for name in ('assets/../hidden.png', 'docs/tool.exe', 'assets/C:bad.png'):
            with self.assertRaises(ValueError):
                list(readme_files(f'![test]({name})'))
