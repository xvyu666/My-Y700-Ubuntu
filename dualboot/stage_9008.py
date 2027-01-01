#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline 9008 Firehose staging helper for TB321FU Kubuntu dual-boot.

Strictly offline: never opens a COM port or writes to a device.
Verifies ext4 superblock (0xEF53) on rootfs.img, splits rootfs.img into
<= 1.5 GiB 4K-aligned chunks (required by 32-bit fh_loader.exe's 2 GiB limit),
enforces a pure-ASCII staging directory, and emits:
  - rawprogram0_linux_all.xml   (BackupGPT + PrimaryGPT + linux_esp + linxroot chunks)
  - rawprogram4_boot_a.xml      (96 MiB dual-boot boot_a)
  - readback_verify.xml         (Primary GPT + boot_a readback for SHA-256 verification)
  - stage_manifest.json         (SHA-256 digests used by flash_9008.ps1)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

SECTOR_BYTES = 4096
BOOT_PART_BYTES = 100_663_296
DEFAULT_BOOT_A_START_SECTOR = 112006
DEFAULT_CHUNK_MIB = 1536  # 1.5 GiB (< 2 GiB 32-bit fh_loader.exe limit)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(8 * 1024 * 1024)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def verify_ascii_path(path: Path) -> None:
    try:
        str(path.resolve()).encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"Staging directory path must be pure ASCII for fh_loader.exe: {path}") from exc


def audit_ext4_rootfs(rootfs_path: Path) -> dict:
    size = rootfs_path.stat().st_size
    if size == 0 or size % SECTOR_BYTES != 0:
        raise ValueError(f"rootfs.img size ({size}) is not 4K-sector aligned")
    with rootfs_path.open("rb") as fh:
        sb = fh.read(2048)
    if len(sb) < 0x488:
        raise ValueError("rootfs.img is too small to contain an ext4 superblock")
    magic = struct.unpack_from("<H", sb, 0x438)[0]
    if magic != 0xEF53:
        raise ValueError(f"rootfs.img is not a valid ext4 image (superblock magic={magic:#06x}, expected 0xef53)")
    vol_name = sb[0x478:0x488].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
    vol_uuid = sb[0x468:0x478].hex()
    return {"size_bytes": size, "volume_label": vol_name, "volume_uuid": vol_uuid}


def stage_9008(
    plan_path: Path,
    gpt_primary: Path,
    gpt_backup: Path,
    grub_img: Path,
    rootfs_img: Path,
    boot_a_img: Path,
    out_dir: Path,
    boot_a_start_sector: int = DEFAULT_BOOT_A_START_SECTOR,
    chunk_mib: int = DEFAULT_CHUNK_MIB,
    restore_boot_a: Path | None = None,
) -> dict:
    if chunk_mib <= 0 or chunk_mib >= 2048:
        raise ValueError("chunk_mib must be between 1 and 2047 (32-bit fh_loader.exe < 2 GiB limit)")
    verify_ascii_path(out_dir)

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    esp_lba = int(plan["sda17_linux_esp"]["first_4k"])
    esp_sectors = int(plan["sda17_linux_esp"]["sectors_4k"])
    root_lba = int(plan["sda18_linxroot"]["first_4k"])
    root_max_bytes = int(plan["sda18_linxroot"]["bytes"])
    bak_lba = int(plan["backup_start_4k_lba"])

    if grub_img.stat().st_size != esp_sectors * SECTOR_BYTES:
        raise ValueError(f"GRUB ESP size ({grub_img.stat().st_size}) does not match planned sda17 ({esp_sectors * SECTOR_BYTES})")
    if boot_a_img.stat().st_size != BOOT_PART_BYTES:
        raise ValueError(f"boot_a image must be exact {BOOT_PART_BYTES} B, got {boot_a_img.stat().st_size}")
    with boot_a_img.open("rb") as fh:
        fh.seek(-64, 2)
        if fh.read(4) != b"AVBf":
            raise ValueError("boot_a image is missing AVBf footer; refuse to stage unsigned boot_a for green-lock flashing")

    rootfs_info = audit_ext4_rootfs(rootfs_img)
    rootfs_size = rootfs_info["size_bytes"]
    if rootfs_size > root_max_bytes:
        raise ValueError(f"rootfs.img ({rootfs_size} B) exceeds planned sda18 linxroot ({root_max_bytes} B)")

    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(gpt_primary, out_dir / "gpt-primary.linux.bin")
    shutil.copyfile(gpt_backup, out_dir / "gpt-backup.linux.bin")
    shutil.copyfile(grub_img, out_dir / "grub_linux_esp.img")
    shutil.copyfile(boot_a_img, out_dir / "boot_a_linux_db.img")
    if restore_boot_a is not None:
        if restore_boot_a.stat().st_size != BOOT_PART_BYTES:
            raise ValueError("restore_boot_a must be exact 96 MiB")
        shutil.copyfile(restore_boot_a, out_dir / "boot_a_restore.img")

    # BackupGPT first, then PrimaryGPT, then linux_esp, then linxroot chunks
    lun0_lines = [
        f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="gpt-backup.linux.bin" label="BackupGPT" num_partition_sectors="5" physical_partition_number="0" start_sector="{bak_lba}"/>',
        '  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="gpt-primary.linux.bin" label="PrimaryGPT" num_partition_sectors="6" physical_partition_number="0" start_sector="0"/>',
        f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="grub_linux_esp.img" label="linux_esp" num_partition_sectors="{esp_sectors}" physical_partition_number="0" start_sector="{esp_lba}"/>',
    ]

    chunk_bytes = chunk_mib * 1024 * 1024
    cur_lba = root_lba
    written = 0
    idx = 0
    chunks: list[dict] = []

    with rootfs_img.open("rb") as rf:
        while written < rootfs_size:
            take = min(chunk_bytes, rootfs_size - written)
            if take % SECTOR_BYTES != 0:
                raise RuntimeError("Chunk size is not 4K aligned")
            cname = f"rootfs_p{idx:02d}.bin"
            cpath = out_dir / cname
            rem = take
            with cpath.open("wb") as cf:
                while rem > 0:
                    buf = rf.read(min(16 * 1024 * 1024, rem))
                    if not buf:
                        break
                    cf.write(buf)
                    rem -= len(buf)
            if cpath.stat().st_size != take:
                raise RuntimeError(f"Short write on {cname}")
            n_sec = take // SECTOR_BYTES
            lun0_lines.append(
                f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="{cname}" label="linxroot_p{idx:02d}" num_partition_sectors="{n_sec}" physical_partition_number="0" start_sector="{cur_lba}"/>'
            )
            chunks.append({"filename": cname, "start_sector": cur_lba, "num_sectors": n_sec, "bytes": take})
            cur_lba += n_sec
            written += take
            idx += 1

    (out_dir / "rawprogram0_linux_all.xml").write_text(
        '<?xml version="1.0" ?>\n<data>\n' + "\n".join(lun0_lines) + "\n</data>\n",
        encoding="utf-8",
    )
    (out_dir / "rawprogram4_boot_a.xml").write_text(
        '<?xml version="1.0" ?>\n<data>\n'
        f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="boot_a_linux_db.img" label="boot_a" num_partition_sectors="24576" physical_partition_number="4" start_sector="{boot_a_start_sector}"/>\n'
        '</data>\n',
        encoding="utf-8",
    )
    if restore_boot_a is not None:
        (out_dir / "rawprogram4_boot_a_restore.xml").write_text(
            '<?xml version="1.0" ?>\n<data>\n'
            f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="boot_a_restore.img" label="boot_a" num_partition_sectors="24576" physical_partition_number="4" start_sector="{boot_a_start_sector}"/>\n'
            '</data>\n',
            encoding="utf-8",
        )
    (out_dir / "readback_verify.xml").write_text(
        '<?xml version="1.0" ?>\n<data>\n'
        '  <read SECTOR_SIZE_IN_BYTES="4096" filename="readback_gpt_pri.bin" num_partition_sectors="6" physical_partition_number="0" start_sector="0"/>\n'
        f'  <read SECTOR_SIZE_IN_BYTES="4096" filename="readback_boot_a.img" num_partition_sectors="24576" physical_partition_number="4" start_sector="{boot_a_start_sector}"/>\n'
        '</data>\n',
        encoding="utf-8",
    )
    (out_dir / "readback_boot_only.xml").write_text(
        '<?xml version="1.0" ?>\n<data>\n'
        f'  <read SECTOR_SIZE_IN_BYTES="4096" filename="readback_boot_a.img" num_partition_sectors="24576" physical_partition_number="4" start_sector="{boot_a_start_sector}"/>\n'
        '</data>\n',
        encoding="utf-8",
    )

    manifest = {
        "schema": 1,
        "boot_a_start_sector": boot_a_start_sector,
        "rootfs": rootfs_info,
        "rootfs_chunks": chunks,
        "sha256": {
            "gpt-primary.linux.bin": sha256_file(out_dir / "gpt-primary.linux.bin"),
            "gpt-backup.linux.bin": sha256_file(out_dir / "gpt-backup.linux.bin"),
            "grub_linux_esp.img": sha256_file(out_dir / "grub_linux_esp.img"),
            "boot_a_linux_db.img": sha256_file(out_dir / "boot_a_linux_db.img"),
        },
    }
    if restore_boot_a is not None:
        manifest["sha256"]["boot_a_restore.img"] = sha256_file(out_dir / "boot_a_restore.img")
    (out_dir / "stage_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", type=Path, required=True, help="linux-gpt-plan.json produced by plan_gpt.py")
    ap.add_argument("--gpt-primary", type=Path, required=True)
    ap.add_argument("--gpt-backup", type=Path, required=True)
    ap.add_argument("--grub", type=Path, required=True, help="Patched grub_linxroot.img from patch_grub.py")
    ap.add_argument("--rootfs", type=Path, required=True, help="Extracted ext4 rootfs.img")
    ap.add_argument("--boot-a", type=Path, required=True, help="Signed 96 MiB dual-boot boot_a.img")
    ap.add_argument("--out-dir", type=Path, required=True, help="Pure-ASCII staging output directory")
    ap.add_argument("--boot-a-start-sector", type=int, default=DEFAULT_BOOT_A_START_SECTOR)
    ap.add_argument("--chunk-mib", type=int, default=DEFAULT_CHUNK_MIB)
    ap.add_argument("--restore-boot-a", type=Path, help="Optional original Android boot_a.img for 1-step rollback")
    args = ap.parse_args(argv)
    try:
        manifest = stage_9008(
            plan_path=args.plan,
            gpt_primary=args.gpt_primary,
            gpt_backup=args.gpt_backup,
            grub_img=args.grub,
            rootfs_img=args.rootfs,
            boot_a_img=args.boot_a,
            out_dir=args.out_dir,
            boot_a_start_sector=args.boot_a_start_sector,
            chunk_mib=args.chunk_mib,
            restore_boot_a=args.restore_boot_a,
        )
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
