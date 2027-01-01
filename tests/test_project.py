import contextlib
import io
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import install as app

check = runpy.run_path(str(app.ROOT/'tools/check-device.py'))
hz = runpy.run_path(str(app.ROOT/'components/power/y700-hz'))


def fake_build(args, **kwargs):
    for name in app.NATIVE[args[-2]]:
        (Path(args[-1])/name).write_bytes(b'test fixture')


class Installer(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name).resolve()
        self.log = contextlib.redirect_stdout(io.StringIO())
        self.log.__enter__()
        self.addCleanup(self.log.__exit__, None, None, None)
        compiler = patch.object(subprocess, 'run', side_effect=fake_build)
        compiler.start()
        self.addCleanup(compiler.stop)

    def test_together(self):
        app.install(self.home, app.MODULES)
        app.install(self.home, app.MODULES)
        for mod in app.MODULES:
            self.assertTrue(app.audit(self.home, mod))
        for p in self.home.rglob('*.qml'):
            self.assertNotIn('@Y700_BIN@', p.read_text(encoding='utf8'))
        app.remove(self.home, ['keyboard'])
        self.assertTrue(app.audit(self.home, 'sidebar'))
        app.remove(self.home, app.MODULES)
        self.assertFalse(any(p.is_file() for p in self.home.rglob('*')))

    def test_separate(self):
        for mod in app.MODULES:
            app.install(self.home, [mod])
            self.assertEqual(len(list((self.home/app.STATE).glob('*.json'))), 1)
            app.remove(self.home, [mod])

    def test_modified(self):
        app.install(self.home, app.MODULES)
        p = self.home/app.BASE/'desktop/metrics'
        p.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            app.remove(self.home, app.MODULES)
        self.assertTrue(app.audit(self.home, 'keyboard'))
        self.assertEqual(p.read_bytes(), b'keep')

    def test_conflict(self):
        p = self.home/app.BASE/'sidebar/side.py'
        p.parent.mkdir(parents=True)
        p.write_bytes(b'old')
        with self.assertRaises(ValueError):
            app.install(self.home, app.MODULES)
        self.assertEqual(p.read_bytes(), b'old')
        self.assertFalse((self.home/app.STATE).exists())

    def test_build_failure(self):
        subprocess.run.side_effect = subprocess.CalledProcessError(2, 'build')
        with self.assertRaises(subprocess.CalledProcessError):
            app.install(self.home, app.MODULES)
        self.assertFalse(any(self.home.iterdir()))

    def test_write_failure(self):
        with patch.object(Path, 'chmod', side_effect=OSError('disk error')):
            with self.assertRaises(OSError):
                app.install(self.home, ['desktop'])
        self.assertFalse(any(p.is_file() for p in self.home.rglob('*')))

    def test_escape(self):
        with self.assertRaises(ValueError):
            app.safe(self.home, Path('../outside'))


class Inputs(unittest.TestCase):
    def test_android_read_only(self):
        calls = []
        def mock(*cmd):
            calls.append(cmd)
            return 'device' if len(cmd) == 2 else 'unknown'
        with patch.dict(check['android'].__globals__, get=mock), patch('shutil.which', return_value='adb'):
            r = check['android']()
        self.assertEqual(len(r), 6)
        self.assertTrue(all(c[1:] == ('get-state',) or c[1:3] == ('shell','getprop') for c in calls))
        self.assertIn('需单独核对', check['assess'](r))

    def test_compare(self):
        old = dict(zip(("ro.product.model","ro.product.device","ro.boot.flash.locked",
                        "ro.boot.vbmeta.device_state","ro.boot.verifiedbootstate"),
                       ("TB321FU","tablet","1","locked","green")))
        self.assertIn("一致", check['compare'](old, old))
        new = {**old, "ro.boot.verifiedbootstate":"orange"}
        self.assertIn("ro.boot.verifiedbootstate", check['compare'](old, new))
        with self.assertRaises(ValueError):
            check['compare'](old, {**old, "ro.product.device":"other"})
        with self.assertRaises(ValueError):
            check['compare']({}, old)

    def test_mismatched_root(self):
        sample = dict(model='TB321FU', compatible='', architecture='aarch64', panels=['csot'],
                      partition_labels={'linxroot':True}, root_is_linxroot=False)
        self.assertIn('差异', check['assess'](sample))

    def test_modes(self):
        output = dict(name='DSI-1', connected=True, enabled=True, currentModeId=42,
                      modes=[dict(id=42, size=dict(width=1600,height=2560), refreshRate=59.99),
                             dict(id=12, size=dict(width=1600,height=2560), refreshRate=120)])
        self.assertEqual(hz['select']([output]), (60,{60:('42',59.99),120:('12',120.0)}))
        output['currentModeId'] = 99
        with self.assertRaises(ValueError):
            hz['select']([output])


if __name__ == '__main__':
    unittest.main()
