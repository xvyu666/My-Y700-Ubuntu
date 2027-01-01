#!/usr/bin/env python3
"""Y700 / Android and Ubuntu fingerprint. Never writes to a device."""
import argparse
import json
import platform
import shutil
import subprocess
from pathlib import Path


def get(*cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    if p.returncode:
        raise RuntimeError("命令未成功。请确认设备已连接并授权，且只有一台目标平板。")
    return p.stdout.strip()


def android():
    if not shutil.which("adb"):
        raise RuntimeError("未找到 adb。请使用 Android 官方 Platform Tools。")
    if get("adb", "get-state") != "device":
        raise RuntimeError("请确认设备已连接且已授权。")
    keys = ["ro.product.model", "ro.product.device", "ro.build.version.release",
            "ro.boot.flash.locked", "ro.boot.vbmeta.device_state", "ro.boot.verifiedbootstate"]
    return {k: get("adb", "shell", "getprop", k) or "unknown" for k in keys}


def proc(path):
    p = Path(path)
    return p.read_bytes().decode(errors="replace").replace("\0", " ").strip() if p.is_file() else ""


def ubuntu():
    dt = "/proc/device-tree/"
    panels = sorted({v for p in Path("/sys/bus/mipi-dsi/devices").glob("*/of_node/compatible")
                     if "tb321fu" in (v := proc(p)).lower()})
    labels = {s: Path("/dev/disk/by-partlabel", s).exists()
              for s in ("userdata", "linux_esp", "linxroot")}
    # A mounted root filesystem may be presented as /dev/root.
    try:
        root = get("findmnt", "-n", "-o", "MAJ:MIN", "/")
        st = Path("/dev/disk/by-partlabel/linxroot").stat()
        import os
        correct = root == f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    except (OSError, RuntimeError):
        correct = False
    return {"model": proc(dt+"model"), "compatible": proc(dt+"compatible"),
            "architecture": platform.machine(), "kernel": platform.release(),
            "panels": panels, "partition_labels": labels, "root_is_linxroot": correct}


def assess(d):
    if "ro.product.model" in d:
        values = [d[k] for k in ("ro.boot.flash.locked", "ro.boot.vbmeta.device_state",
                                  "ro.boot.verifiedbootstate")]
        state = "安卓报告锁定、绿色启动状态" if values == ["1","locked","green"] else "状态不完全匹配，需单独核对"
        board = (d.get("ro.product.model","")+" "+d.get("ro.product.device","")).lower()
        match = "识别到 TB321FU" if "tb321fu" in board else "未识别出 TB321FU，请另行核实机型"
        return match + "。" + state + "。本结果不代表支持安装第二系统。"
    ok = ("tb321fu" in (d["model"]+d["compatible"]).lower()
          and d["architecture"] in ("aarch64","arm64")
          and any("csot" in v.lower() for v in d["panels"])
          and all(d["partition_labels"].values()) and d["root_is_linxroot"])
    return ("与参考机硬件和分区标签相符。仍需实测两边启动。" if ok else
            "与参考机环境存在差异或信息不足。请勿套用其分区和内核配置。")


def compare(old, new):
    keys = ("ro.product.model","ro.product.device","ro.boot.flash.locked",
            "ro.boot.vbmeta.device_state","ro.boot.verifiedbootstate")
    if not isinstance(old, dict) or any(not isinstance(d.get(k),str) or
            d[k].lower() in ("", "unknown") for k in keys for d in (old,new)):
        raise ValueError("缺少可对照的机型或启动状态，不能得出结论")
    if any(old[k] != new[k] for k in keys[:2]):
        raise ValueError("前后机型或设备代号不一致，请检查是否连接了同一台平板")
    changed = [k for k in keys[2:] if old[k] != new[k]]
    return ("前后发生变化的字段 " + "、".join(changed) if changed else
            "两次读取的三项启动状态一致。仅比较两个时点，无法证明中间发生了什么。")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("system", choices=["android", "ubuntu"])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--save", type=Path, help="在电脑新建 Android 状态记录，不覆盖现有文件")
    group.add_argument("--compare", type=Path, help="将 Android 当前状态与旧文件对照")
    args = ap.parse_args()
    if args.system != "android" and (args.save or args.compare):
        ap.error("记录与对照仅适用于 Android")
    try:
        report = android() if args.system == "android" else ubuntu()
        print(json.dumps(report, indent=2, ensure_ascii=False))
        print(assess(report))
        if args.save:
            with args.save.open("x", encoding="utf8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2)
        if args.compare:
            print(compare(json.loads(args.compare.read_text(encoding="utf8")), report))
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as e:
        ap.exit(2, "检查未完成 "+str(e)+"\n")
