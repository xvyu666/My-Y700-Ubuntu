#!/usr/bin/env python3
"""Build under a disposable home. No service activation, input or hardware access."""
import os
import platform
from pathlib import Path
import tempfile
import sys
import subprocess

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from install import install, audit, remove, MODULES, BASE


def test(home):
    subprocess.run(['bash',str(root/'tools/build.sh'),'contact',str(home/'build')], check=True)
    install(home, MODULES)
    install(home, MODULES)
    paths = [p for m in MODULES for p in audit(home,m)]
    binaries = [home/'build/my-y700-contact',home/BASE/'keyboard/liby700focus.so',
                home/BASE/'sidebar/rotation',home/BASE/'sidebar/wheel-ei']
    for p in binaries:
        buf = p.read_bytes()[:20]
        assert buf.startswith(b'\x7fELF') and int.from_bytes(buf[18:20], 'little') == 183
    env = dict(os.environ, HOME=str(home), XDG_CACHE_HOME=str(home/'cache'),
               XDG_CONFIG_HOME=str(home/'.config'), XDG_DATA_HOME=str(home/'.local/share'),
               QT_QPA_PLATFORM='offscreen')
    subprocess.run(['dbus-run-session','--','/usr/bin/python3',__file__,'qml'],env=env,check=True)
    remove(home, MODULES)
    assert not any(p.exists() for p in paths)
    print('ARM64 build, staging, verification and removal OK')


def qml():
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtQml import QQmlComponent, QQmlEngine
    from PyQt6.QtCore import QUrl
    app = QGuiApplication([])
    engine = QQmlEngine()
    files = list((Path.home()/'.local/share').rglob('*.qml'))
    assert len(files) == 8
    for path in files:
        obj = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
        assert obj.isReady(), obj.errorString()
        print(path.parent.parent.parent.name, path.name, 'Ready')


if __name__ == '__main__':
    assert platform.machine() in ('arm64','aarch64') and os.geteuid() != 0
    if sys.argv[1:] == ['qml']:
        qml()
    else:
        with tempfile.TemporaryDirectory() as d:
            test(Path(d).resolve())
