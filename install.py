#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""My Y700 Ubuntu · 当前用户的 KDE 组件安装器"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
BASE = Path('.local/share/my-y700')
UNITS = Path('.config/systemd/user')
STATE = Path('.local/state/my-y700')
MODULES = ('keyboard', 'sidebar', 'desktop')
APP = Path('.local/share/plasma/plasmoids')
NATIVE = {'keyboard': ['liby700focus.so'], 'sidebar': ['rotation', 'wheel-ei']}
SERVICES = {
    'keyboard': ('keyboard.py', 'fyi.fortime.Fcitx5Osk'),
    'sidebar': ('side.py', 'org.y700.Side'),
    'desktop': ('y700-assist hold', 'org.y700.HideTop'),
}


def files(module, home, build=None):
    """Map a fixed set of relative paths to bytes and modes. None denotes a build output."""
    out = {}
    prefix = BASE/module
    src = ROOT/'components'/module
    for p in sorted(src.rglob('*')):
        if not p.is_file() or p.is_symlink() or '__pycache__' in p.parts:
            continue
        rel = p.relative_to(src)
        if module == 'desktop' and rel.parts[0].startswith('org.y700.') and p.name in ('main.qml','metadata.json'):
            data = p.read_text(encoding='utf8').replace('@Y700_BIN@', (home/prefix).as_posix())
            out[APP/rel] = (data.encode(), 0o644)
        elif (module != 'desktop' and p.suffix in ('.qml', '.js', '.py')) or p.name in ('metrics','y700-assist','y700-hud-metrics'):
            out[prefix/rel] = (p.read_bytes(), 0o644 if p.suffix else 0o755)
    for name in NATIVE.get(module, []):
        out[prefix/name] = ((build/name).read_bytes() if build else None, 0o755)
    entry, bus = SERVICES[module]
    name = 'my-y700-'+('hide' if module == 'desktop' else module)+'.service'
    # Avoid claiming a legacy unit's systemd BusName when both files exist.
    service_type = 'Type=dbus\nBusName='+bus if module == 'desktop' else 'Type=exec'
    unit = f"""[Unit]
Description=My Y700 {module}
PartOf=graphical-session.target
StartLimitIntervalSec=60
StartLimitBurst=4

[Service]
{service_type}
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 %h/{prefix.as_posix()}/{entry}
TimeoutStartSec=25
TimeoutStopSec=6
"""
    if module != 'desktop':
        unit += 'Restart=on-failure\nRestartSec=4\n\n[Install]\nWantedBy=graphical-session.target\n'
        out[UNITS/('graphical-session.target.d/'+name+'.conf')] = (
            f'[Unit]\nWants={name}\n'.encode(), 0o644)
    out[UNITS/name] = (unit.encode(), 0o644)
    if module == 'keyboard':
        out[Path('.local/share/fcitx5/addon/y700focus.conf')] = (f"""[Addon]
Name=Y700 Keyboard Focus
Category=Module
Version=1.0
Library={(home/prefix).as_posix()}/liby700focus
Type=SharedLibrary
OnDemand=False

[Addon/Dependencies]
0=core:5.1.19
""".encode(), 0o644)
        out[Path('.local/share/applications/my-y700-keyboard.desktop')] = (b"""[Desktop Entry]
Type=Application
Name=Y700 Keyboard
Icon=input-keyboard
Exec=busctl --user call fyi.fortime.Fcitx5Osk /fyi/fortime/Fcitx5Osk/Controller fyi.fortime.Fcitx5Osk.Controller1 ForceShow
Categories=Utility;
""", 0o644)
    return out


def safe(home, rel):
    p = home/rel
    if rel.is_absolute() or '..' in rel.parts or p.is_symlink() or p.resolve() != p:
        raise ValueError(f'拒绝链接或越界路径 {rel}')
    return p


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifest(home, module):
    return safe(home, STATE/(module+'.json'))


def audit(home, module, allow_missing=False):
    record = manifest(home, module)
    if not record.exists():
        if allow_missing:
            return []
        raise ValueError(f'{module} 未安装')
    owned = json.loads(record.read_text())
    expected = files(module, home)
    if set(owned) != {p.as_posix() for p in expected}:
        raise ValueError(f'{module} 清单与源码版本不一致，请用安装时的版本卸载')
    paths = []
    for r, (data, mode) in expected.items():
        p = safe(home, r)
        if not p.is_file() or digest(p.read_bytes()) != owned[r.as_posix()]:
            raise ValueError(f'文件已丢失或被修改，保留现场 {r}')
        if os.name == 'posix' and p.stat().st_mode & 0o777 != mode:
            raise ValueError(f'文件权限已更改 {r}')
        paths.append(p)
    return paths + [record]


def check(modules):
    if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
        raise ValueError('目标为 ARM64 Linux，其他系统可用 plan 查看清单')
    if os.geteuid() == 0:
        raise ValueError('请在普通桌面用户会话运行，不要用 sudo')
    if not os.getenv('WAYLAND_DISPLAY') or 'KDE' not in os.getenv('XDG_CURRENT_DESKTOP',''):
        raise ValueError('请在 KDE Wayland 的终端中运行')
    if any(os.environ.get(k, str(Path.home()/v)) != str(Path.home()/v) for k, v in
           [('XDG_CONFIG_HOME','.config'), ('XDG_DATA_HOME','.local/share'), ('XDG_STATE_HOME','.local/state')]):
        raise ValueError('暂只支持标准 XDG 目录')
    needs = ['systemctl','busctl','notify-send','plasmashell']
    imports = 'import dbus'
    if set(modules) & NATIVE.keys():
        needs += ['gcc','g++']
        imports += ', dbus.mainloop.glib, gi, PyQt6.QtQuick, PyQt6.QtQml, PyQt6.QtWidgets'
    if 'keyboard' in modules:
        needs += ['fcitx5','/usr/share/plasma/keyboard/layouts/zh_CN/main.qml']
    missing = [x for x in needs if not (Path(x).is_file() if '/' in x else shutil.which(x))]
    if missing:
        raise ValueError('缺少依赖 '+' '.join(missing))
    subprocess.run(['/usr/bin/python3','-c',imports], check=True)
    print('桌面与基础运行依赖通过。安装时再检查编译依赖。')


def install(home, modules):
    if os.name == "posix" and not re.fullmatch(r'[/\w.-]+', home.as_posix()):
        raise ValueError('用户目录含不支持的特殊字符')
    pending = []
    for mod in modules:
        if audit(home, mod, True):
            print(mod, '已安装，跳过。更新请先卸载旧版')
            continue
        for rel in files(mod, home):
            if safe(home, rel).exists():
                raise ValueError(f'已存在，未覆盖 {rel}')
        pending.append(mod)
    created = []
    with tempfile.TemporaryDirectory() as temp:
        build = Path(temp)
        for mod in pending:
            if mod in NATIVE:
                subprocess.run(['bash', str(ROOT/'tools/build.sh'), mod, str(build)], check=True)
        try:
            for mod in pending:
                payload = files(mod, home, build)
                sums = {r.as_posix(): digest(data) for r, (data, _) in payload.items()}
                payload[STATE/(mod+'.json')] = (json.dumps(sums, indent=2).encode(), 0o600)
                for rel, (data, mode) in payload.items():
                    p = safe(home, rel)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    with p.open('xb') as f:
                        created.append(p)
                        f.write(data)
                    p.chmod(mode)
                audit(home, mod)
        except BaseException:
            for p in reversed(created):
                p.unlink(missing_ok=True)
            raise
    print('已写入', len(created), '个文件。请按 docs/02-components.md 完成首次设置。')


def remove(home, mods):
    targets = [p for m in mods for p in audit(home,m,True)]
    for p in targets:
        p.unlink()
    print('移除', len(targets), '个文件，用户偏好保留')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['plan','check','install','verify','remove'])
    ap.add_argument('module', choices=[*MODULES,'all'])
    args = ap.parse_args()
    mods = MODULES if args.module == 'all' else (args.module,)
    home = Path.home().resolve()
    if args.action == 'plan':
        for m in mods:
            print(f'[{m}]')
            for path in files(m, home):
                print('~/'+path.as_posix())
        return
    if args.action in ('install','check'):
        check(mods)
        if args.action == 'install':
            # A second provider of either session bus name would race at login.
            for m in mods:
                if m in NATIVE and not manifest(home, m).exists():
                    unit = 'fcitx5-osk' if m == 'keyboard' else 'y700-side'
                    bus = SERVICES[m][1]
                    if (subprocess.run(['systemctl','--user','is-enabled','--quiet',unit+'.service']).returncode == 0
                            or subprocess.run(['busctl','--user','--quiet','status',bus],
                                              capture_output=True).returncode == 0):
                        raise ValueError(f'检测到已有 {unit} 或同名总线服务，请先处理冲突')
            install(home, mods)
    elif args.action == 'verify':
        for m in mods:
            print(m, len(audit(home,m))-1, '个文件校验通过')
    else:
        if platform.system() != 'Linux' or os.geteuid() == 0:
            raise ValueError('请使用原 Linux 桌面账户卸载')
        remove(home, mods)
    if args.action in ('install','remove'):
        print('请保存工作并注销后重新登录。面板按教程单独处理。')
        subprocess.run(['systemctl','--user','daemon-reload'], check=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit('未完成 · '+str(exc))
