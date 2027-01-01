#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Local, JSON-only handoff. The default operation is inspection."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import install as app

spec = importlib.util.spec_from_file_location("device", ROOT/"tools/check-device.py")
device = importlib.util.module_from_spec(spec)
spec.loader.exec_module(device)
KEYS = ("ro.boot.flash.locked", "ro.boot.vbmeta.device_state", "ro.boot.verifiedbootstate")
LEGACY = {"keyboard": "fcitx5-osk.service", "sidebar": "y700-side.service"}
DEPS = {
    "base": "python3-dbus libnotify-bin qml6-module-org-kde-kirigami",
    "touch": "build-essential python3-gi python3-pyqt6 python3-pyqt6.qtqml python3-pyqt6.qtquick "
             "layer-shell-qt qml6-module-org-kde-layershell qml6-module-qtquick-controls "
             "qml6-module-qtquick-layouts qml6-module-qtquick-window",
    "keyboard": "fcitx5 fcitx5-config-qt fcitx5-pinyin fcitx5-frontend-all plasma-keyboard "
                "libfcitx5core-dev libfcitx5utils-dev libfcitx5config-dev",
    "sidebar": "libkscreen-dev qt6-base-dev libei-dev xdg-desktop-portal-kde",
    "desktop": "qml6-module-org-kde-plasma-plasma5support plasma-systemmonitor",
}


def read(*cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def is_board(s):
    return bool(re.search(r'(?<![a-z0-9])tb321fu(?![a-z0-9])', s.lower()))


def android(before=None):
    data = device.android()
    result = {"status": "android_observed", "observation": data,
              "model_matches": is_board(data["ro.product.model"]+" "+data["ro.product.device"]),
              "reports_locked_green": [data[k] for k in KEYS] == ["1","locked","green"],
              "next": "stop_android", "writes": []}
    if before:
        old = json.loads(before.read_text(encoding="utf8"))
        device.compare(old, data)
        result["changed_fields"] = [k for k in KEYS if old[k] != data[k]]
    return result, 0


def profile(data):
    labels = data.get("partition_labels", {})
    return {
        "model": is_board(data["model"]+" "+data["compatible"]),
        "architecture": data["architecture"] in ("aarch64", "arm64"),
        "panel": any("csot" in p.lower() and is_board(p) for p in data["panels"]),
        "labels": all(labels.get(k) for k in ("userdata", "linux_esp", "linxroot")),
        "root_matches": data["root_is_linxroot"] is True,
    }


def dependencies(mods):
    groups = ["base", *mods]
    if set(mods) & LEGACY.keys():
        groups.append("touch")
    names = sorted({n for g in groups for n in DEPS[g].split()})
    raw = read("dpkg-query", "-W", "-f="+"${binary:Package} ${db:Status-Status}\\n")
    if raw is None:
        return None
    available = {line.split()[0].split(":")[0] for line in raw.splitlines()
                 if line.endswith(" installed")}
    return sorted(set(names)-available)


def session_ok():
    runtime = os.getenv("XDG_RUNTIME_DIR", "")
    display = os.getenv("WAYLAND_DISPLAY", "")
    return bool(runtime and display and "KDE" in os.getenv("XDG_CURRENT_DESKTOP", "")
                and (Path(runtime)/display).is_socket() and (Path(runtime)/"bus").is_socket()
                and read("systemctl","--user","show","--property=Version") is not None)


def module_state(home, mod, session):
    unit = "my-y700-"+mod+".service"
    result = {"state": "absent", "blockers": []}
    try:
        owned = app.audit(home, mod, True)
        if owned:
            result.update(state="verified_files", files=len(owned)-1)
        else:
            conflicts = [str(r) for r in app.files(mod, home) if app.safe(home,r).exists()]
            if conflicts:
                result.update(state="unmanaged", existing=conflicts)
                result["blockers"].append("existing_files")
    except (ValueError, OSError, TypeError, KeyError):
        result.update(state="review_required")
        result["blockers"].append("modified_or_unsafe_path")
        return result
    if session and mod in LEGACY:
        name = app.SERVICES[mod][1]
        active = read("systemctl","--user","is-active",unit) == "active"
        bus = read("busctl","--user","call","org.freedesktop.DBus","/org/freedesktop/DBus",
                   "org.freedesktop.DBus","NameHasOwner","s",name)
        legacy = read("systemctl","--user","is-enabled",LEGACY[mod])
        old_active = read("systemctl","--user","is-active",LEGACY[mod]) == "active"
        result.update(active=active, bus_owned=bus == "b true", old_unit=legacy,
                      old_unit_active=old_active)
        if old_active:
            result["blockers"].append("legacy_unit_active")
        if bus not in ("b true","b false"):
            result["blockers"].append("bus_unknown")
        if legacy in ("enabled", "enabled-runtime", "linked", "linked-runtime"):
            result["blockers"].append("legacy_unit_enabled")
        if bus == "b true" and (not active or not owned):
            result["blockers"].append("existing_provider")
    return result


def panels():
    # Read only known Plasma properties, never window titles or launcher contents.
    try:
        import dbus
        bus = dbus.SessionBus()
        if not bus.name_has_owner("org.kde.plasmashell"):
            return None
        p = dbus.Interface(bus.get_object("org.kde.plasmashell","/PlasmaShell"),"org.kde.PlasmaShell")
        raw = p.evaluateScript("""print(JSON.stringify(panels().map(function(p) {
            return [p.location,p.height,p.lengthMode,p.hiding,p.floating,
                    p.widgets().map(function(w){return w.type})]
        })))""", timeout=6)
        data = json.loads(str(raw))
        expected = {"top": (30,"fill","none",False,"org.y700.statusbar.hud"),
                    "bottom": (54,"fit","dodgewindows",True,"org.kde.plasma.icontasks"),
                    "right": (46,"fit","none",True,"org.y700.assistive.ball")}
        result = {}
        for edge, spec in expected.items():
            current = [x for x in data if x[0] == edge]
            if not current:
                result[edge] = "free"
            elif (len(current) == 1 and tuple(current[0][1:5]) == spec[:4]
                  and spec[4] in current[0][5]):
                result[edge] = "reference_widget_and_size"
            else:
                result[edge] = "occupied"
        return result
    except Exception:
        return None


def assess(mods):
    if platform.system() != "Linux" or os.geteuid() == 0:
        raise ValueError("Run in the target tablet's ordinary Linux user session")
    home = Path.home().resolve()
    observed = device.ubuntu()
    checks = profile(observed)
    osinfo = platform.freedesktop_os_release()
    release = osinfo.get("VERSION_ID","")
    plasma = read("dpkg-query","-W","-f="+"${Version}","plasma-workspace") or ""
    checks["ubuntu"] = osinfo.get("ID") == "ubuntu" and release == "26.04"
    checks["plasma"] = bool(re.match(r"^(?:\d+:)?6\.6\.",plasma))
    session = session_ok()
    checks["session"] = session
    if session:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                app.check(mods)
            checks["runtime"] = True
        except (ValueError, OSError, subprocess.SubprocessError):
            checks["runtime"] = False
    details = {m: module_state(home, m, session) for m in mods}
    missing = dependencies(mods)
    layout = panels() if session and "desktop" in mods else None
    blockers = [k for k,v in checks.items() if not v]
    blockers += [m+"."+b for m in mods for b in details[m]["blockers"]]
    pending = [m for m in mods if details[m]["state"] == "absent"]
    if pending and missing != []:
        blockers.append("dependencies")
    status = "blocked" if blockers else "ready" if pending else "files_verified"
    present = [m for m in mods if details[m]["state"] == "unmanaged"
               or details[m].get("old_unit_active") or "existing_provider" in details[m]["blockers"]]
    if present and all(checks.values()) and all(details[m]["state"] != "review_required" for m in mods):
        status = "existing_setup"
    todo = [m for m in mods if m in LEGACY and details[m]["state"] == "verified_files"
            and not (details[m].get("active") and details[m].get("bus_owned"))]
    return {"status": status, "checks": checks, "kernel": observed["kernel"], "ubuntu": release,
            "plasma": plasma, "modules": details, "pending": [m for m in pending if m not in present], "blockers": blockers,
            "existing_components": present,
            "missing_packages": missing, "panels": layout, "services_to_check": todo,
            "writes": [], "next": {"existing_setup":"preserve_current_setup", "blocked":"review_blockers", "ready":"request_install_approval",
                                    "files_verified":"verify_session_and_physical_screen"}[status]}


def operate(module, action):
    mods = app.MODULES if module == "all" else (module,)
    result = assess(mods)
    if result["blockers"] or result["status"] == "existing_setup":
        return result, 3
    if action == "inspect":
        return result, 0
    if action == "install":
        if not result["pending"]:
            return result, 0
        cmd = ["/usr/bin/python3","-B",str(ROOT/"install.py"),"install",module]
    else:
        if module != "desktop" or result["pending"] or not result["panels"]:
            result.update(status="blocked", next="require_verified_desktop_and_panel_preview")
            return result, 3
        if "free" not in result["panels"].values():
            result.update(next="review_existing_panels")
            return result, 0
        cmd = ["/usr/bin/python3","-B",str(ROOT/"tools/layout.py"),"--apply"]
    print("Executing approved action:", action, file=sys.stderr)
    code = subprocess.run(cmd, stdout=sys.stderr).returncode
    after = assess(mods)
    after["attempted"] = action
    after["writes"] = ["user_component_files" if action == "install" else "layout_backup_and_panels"]
    if code or after["blockers"] or after["pending"]:
        after.update(status="review_required", next="inspect_local_errors_and_verify_before_retry")
        return after, 4
    after["next"] = "save_work_and_relogin_manually" if action == "install" else "inspect_panel_widgets"
    return after, 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="system",required=True)
    a = commands.add_parser("android")
    a.add_argument("--compare",type=Path)
    u = commands.add_parser("ubuntu")
    u.add_argument("--module",choices=[*app.MODULES,"all"],default="all")
    g = u.add_mutually_exclusive_group()
    g.add_argument("--install",action="store_true")
    g.add_argument("--apply-layout",action="store_true")
    args = cli.parse_args()
    try:
        if args.system == "android":
            report, code = android(args.compare)
        else:
            report, code = operate(args.module, "install" if args.install else
                                   "layout" if args.apply_layout else "inspect")
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as e:
        print(str(e), file=sys.stderr)
        report, code = {"status":"error", "next":"review_local_error", "error":type(e).__name__}, 2
    print(json.dumps({"schema":1, "system":args.system, **report},ensure_ascii=True,indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
