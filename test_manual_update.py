from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import manual_update
from package_windows import validate_layout


class ManualReleasePage(TestCase):
    def test_only_explicit_open_of_fixed_release_url(self):
        app = Mock()
        with patch('os.startfile', create=True) as start:
            app.is_api_connected.return_value = False
            manual_update.check_update(app)
            start.assert_not_called()
            app.is_api_connected.return_value = True
            manual_update.check_update(app)
            start.assert_called_once_with('https://github.com/FURUYAN1234/clip-drop/releases')
            start.side_effect = OSError
            manual_update.check_update(app)
            self.assertIn('https://github.com/FURUYAN1234/clip-drop/releases',
                          app.status.configure.call_args.kwargs['text'])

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
