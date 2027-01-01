#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Preview the layout by default. Only add panels on unoccupied edges."""
import argparse
import os
from pathlib import Path
import tempfile
import sys
import shutil

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from install import audit


def main():
    import dbus
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    script = (root/'components/desktop/layout.js').read_text(encoding='utf8')
    plasma = dbus.Interface(dbus.SessionBus().get_object("org.kde.plasmashell", "/PlasmaShell"),
                            "org.kde.PlasmaShell")
    print(plasma.evaluateScript(script, timeout=8))
    if not args.apply:
        return
    home = Path.home().resolve()
    audit(home, 'desktop')
    config = home/'.config'
    applets = config/'plasma-org.kde.plasma.desktop-appletsrc'
    if not applets.is_file() or os.geteuid() == 0:
        sys.exit('请在已有 Plasma 配置的普通用户会话运行')
    base = home/'.local/state/my-y700'
    backup = Path(tempfile.mkdtemp(prefix='layout-', dir=base))
    for p in (applets, config/'plasmashellrc'):
        if p.is_file():
            shutil.copyfile(p, backup/p.name)
    print('修改前的本机配置备份', backup, flush=True)
    report = plasma.evaluateScript(script.replace('false /* APPLY */','true'), timeout=30)
    (backup/'added.txt').write_text(str(report), encoding='utf8')
    print(report)


if __name__ == '__main__':
    main()
