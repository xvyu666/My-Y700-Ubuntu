#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline LUN0 GPT planner for TB321FU Android + Kubuntu dual-boot.

Strictly offline: never connects to or writes to any device.
Reads backed-up LUN0 Primary GPT (24 KiB, LBA 0..5) and Backup GPT (20 KiB,
tail 5 LBAs), asserts sda1..sda15 byte-for-byte immutability, shrinks sda16
('userdata') by the requested Linux allocation, creates sda17 ('linux_esp',
FAT32 EFI System Partition) and sda18 ('linxroot', Linux Filesystem Data),
recalculates all GPT CRC32 checksums, and outputs 9008 apply/restore XMLs
plus the safe F2FS shrink target for f2fs-shrink.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import uuid
import zlib
from pathlib import Path

SECTOR_BYTES = 4096
PRIMARY_GPT_SECTORS = 6
BACKUP_GPT_SECTORS = 5
ALIGN_1MIB_SECTORS = 256  # 256 * 4096 = 1 MiB
EFI_SYSTEM_GUID = uuid.UUID("C12A7328-F81F-11D2-BA4B-00A0C93EC93B")
LINUX_DATA_GUID = uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_entry(type_guid: uuid.UUID, part_guid: uuid.UUID, first_lba: int, last_lba: int, name: str) -> bytes:
    out = bytearray(128)
    out[0:16] = type_guid.bytes_le
    out[16:32] = part_guid.bytes_le
    struct.pack_into("<QQQ", out, 32, first_lba, last_lba, 0)
    encoded = name.encode("utf-16le")
    if len(encoded) > 72:
        raise ValueError(f"Partition name too long for GPT UTF-16LE slot: {name!r}")
    out[56 : 56 + len(encoded)] = encoded
    return bytes(out)


def verify_gpt_crc(pri: bytes, bak: bytes, total_lbas: int) -> None:
    if len(pri) != PRIMARY_GPT_SECTORS * SECTOR_BYTES:
        raise ValueError(f"Primary GPT must be {PRIMARY_GPT_SECTORS * SECTOR_BYTES} B, got {len(pri)}")
    if len(bak) != BACKUP_GPT_SECTORS * SECTOR_BYTES:
        raise ValueError(f"Backup GPT must be {BACKUP_GPT_SECTORS * SECTOR_BYTES} B, got {len(bak)}")

    backup_start_lba = total_lbas - BACKUP_GPT_SECTORS
    bak_hdr = bak[len(bak) - SECTOR_BYTES : len(bak) - SECTOR_BYTES + 92]
    if bak_hdr[:8] != b"EFI PART":
        raise ValueError("backup: missing EFI PART signature")
    bak_part_lba = struct.unpack_from("<Q", bak_hdr, 72)[0]
    bak_tbl_off = (bak_part_lba - backup_start_lba) * SECTOR_BYTES
    if bak_tbl_off < 0 or bak_tbl_off >= len(bak) - SECTOR_BYTES:
        raise ValueError(f"backup: unexpected partition entry LBA {bak_part_lba}")

    for label, region, hdr_off, tbl_off in (
        ("primary", pri, SECTOR_BYTES, 2 * SECTOR_BYTES),
        ("backup", bak, len(bak) - SECTOR_BYTES, bak_tbl_off),
    ):
        hdr = region[hdr_off : hdr_off + 92]
        if hdr[:8] != b"EFI PART":
            raise ValueError(f"{label}: missing EFI PART signature")
        hdr_sz = struct.unpack_from("<I", hdr, 12)[0]
        if hdr_sz != 92:
            raise ValueError(f"{label}: unsupported GPT header size {hdr_sz}")
        stored_hdr_crc = struct.unpack_from("<I", hdr, 16)[0]
        zeroed = bytearray(hdr)
        struct.pack_into("<I", zeroed, 16, 0)
        calc_hdr_crc = zlib.crc32(zeroed) & 0xFFFFFFFF
        if stored_hdr_crc != calc_hdr_crc:
            raise ValueError(f"{label}: header CRC32 mismatch ({stored_hdr_crc:#x} != {calc_hdr_crc:#x})")

        num_parts, ent_sz, stored_tbl_crc = struct.unpack_from("<III", hdr, 80)
        tbl = region[tbl_off : tbl_off + num_parts * ent_sz]
        calc_tbl_crc = zlib.crc32(tbl) & 0xFFFFFFFF
        if stored_tbl_crc != calc_tbl_crc:
            raise ValueError(f"{label}: partition array CRC32 mismatch ({stored_tbl_crc:#x} != {calc_tbl_crc:#x})")


def write_gpt_xml(path: Path, pri_name: str, bak_name: str, backup_start_lba: int, total_lbas: int) -> None:
    xml = f"""<?xml version="1.0" ?>
<data>
  <!-- TB321FU LUN0 GPT-only 9008 XML (4K sectors; sda1..sda15 starting at LBA 6 are untouched) -->
  <!-- Writes Backup GPT first (LBA {backup_start_lba}..{total_lbas - 1}), then Primary GPT (LBA 0..5) -->
  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="{bak_name}" label="BackupGPT" num_partition_sectors="5" partofsingleimage="true" physical_partition_number="0" readbackverify="true" size_in_KB="20.0" sparse="false" start_byte_hex="{backup_start_lba * SECTOR_BYTES:#x}" start_sector="{backup_start_lba}" />
  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="{pri_name}" label="PrimaryGPT" num_partition_sectors="6" partofsingleimage="true" physical_partition_number="0" readbackverify="true" size_in_KB="24.0" sparse="false" start_byte_hex="0x0" start_sector="0" />
</data>
"""
    path.write_text(xml, encoding="utf-8")


def plan_gpt(
    primary_in: Path,
    backup_in: Path,
    out_dir: Path,
    linux_gib: int = 150,
    esp_mib: int = 256,
    margin_mib: int = 16,
) -> dict:
    if linux_gib < 24:
        raise ValueError("linux_gib must be at least 24 GiB (Kubuntu rootfs image is 20 GiB)")
    if esp_mib < 64 or (esp_mib * 1024 * 1024) % SECTOR_BYTES != 0:
        raise ValueError("esp_mib must be at least 64 MiB and 4K-aligned")
    if margin_mib < 4:
        raise ValueError("margin_mib must be at least 4 MiB")

    pri_raw = primary_in.read_bytes()
    bak_raw = backup_in.read_bytes()
    if len(pri_raw) != PRIMARY_GPT_SECTORS * SECTOR_BYTES:
        raise ValueError(f"Expected {PRIMARY_GPT_SECTORS * SECTOR_BYTES} B primary GPT, got {len(pri_raw)}")
    if len(bak_raw) != BACKUP_GPT_SECTORS * SECTOR_BYTES:
        raise ValueError(f"Expected {BACKUP_GPT_SECTORS * SECTOR_BYTES} B backup GPT, got {len(bak_raw)}")

    pri_hdr = pri_raw[SECTOR_BYTES : SECTOR_BYTES + 92]
    if pri_hdr[:8] != b"EFI PART":
        raise ValueError("Primary GPT missing EFI PART header")
    cur_lba, backup_lba, first_usable, last_usable = struct.unpack_from("<QQQQ", pri_hdr, 24)
    part_lba, num_parts, ent_sz = struct.unpack_from("<QII", pri_hdr, 72)
    if cur_lba != 1 or part_lba != 2 or ent_sz != 128 or num_parts < 18:
        raise ValueError(f"Unsupported LUN0 GPT geometry: cur={cur_lba}, part_lba={part_lba}, entries={num_parts}x{ent_sz}")

    total_lbas = backup_lba + 1
    verify_gpt_crc(pri_raw, bak_raw, total_lbas)

    table = bytearray(pri_raw[2 * SECTOR_BYTES : 2 * SECTOR_BYTES + num_parts * ent_sz])

    # Snapshot sda1..sda15 so we enforce byte-for-byte immutability
    protected_before = bytes(table[: 15 * ent_sz])

    # Verify sda16 is 'userdata' and sda17/sda18 are empty
    sda16_ent = table[15 * ent_sz : 16 * ent_sz]
    sda16_name = sda16_ent[56:128].decode("utf-16le", errors="ignore").rstrip("\x00")
    sda16_first, sda16_last = struct.unpack_from("<QQ", sda16_ent, 32)
    if sda16_name != "userdata":
        raise ValueError(f"Partition 16 is {sda16_name!r}, expected 'userdata'")
    if any(b != 0 for b in table[16 * ent_sz : 18 * ent_sz]):
        raise ValueError("Partitions 17/18 are already occupied; refusing to overwrite existing tail partitions")

    # Align Linux tail end down to a 1 MiB boundary inside last_usable
    # On 512 GiB TB321FU (last_usable=123,365,370), this yields 123,365,119.
    linux_end_exclusive = ((last_usable + 1) // ALIGN_1MIB_SECTORS) * ALIGN_1MIB_SECTORS
    linux_last = linux_end_exclusive - 1
    total_linux_sectors = (linux_gib * 1024 * 1024 * 1024) // SECTOR_BYTES
    esp_sectors = (esp_mib * 1024 * 1024) // SECTOR_BYTES
    root_sectors = total_linux_sectors - esp_sectors
    if root_sectors * SECTOR_BYTES < 20 * 1024 * 1024 * 1024:
        raise ValueError("Resulting linxroot partition would be smaller than 20 GiB")

    esp_first = linux_end_exclusive - total_linux_sectors
    esp_last = esp_first + esp_sectors - 1
    root_first = esp_last + 1
    root_last = linux_last
    new_sda16_last = esp_first - 1

    min_android_sectors = (16 * 1024 * 1024 * 1024) // SECTOR_BYTES
    if new_sda16_last <= sda16_first + min_android_sectors:
        raise ValueError("Requested linux_gib leaves too little space for Android userdata (< 16 GiB)")
    if new_sda16_last >= sda16_last:
        raise ValueError("Calculated new userdata end does not shrink userdata")

    # Shrink sda16 end LBA
    struct.pack_into("<Q", table, 15 * ent_sz + 40, new_sda16_last)

    # Create sda17 (linux_esp) and sda18 (linxroot) with deterministic GUIDs
    esp_guid = uuid.uuid5(uuid.NAMESPACE_DNS, f"tb321fu-linux-esp-{linux_gib}g-{esp_mib}m")
    root_guid = uuid.uuid5(uuid.NAMESPACE_DNS, f"tb321fu-linxroot-{linux_gib}g-{esp_mib}m")
    table[16 * ent_sz : 17 * ent_sz] = make_entry(EFI_SYSTEM_GUID, esp_guid, esp_first, esp_last, "linux_esp")
    table[17 * ent_sz : 18 * ent_sz] = make_entry(LINUX_DATA_GUID, root_guid, root_first, root_last, "linxroot")

    # Hard invariant: sda1..sda15 untouched byte-for-byte
    if bytes(table[: 15 * ent_sz]) != protected_before:
        raise RuntimeError("CRITICAL: protected partitions sda1..sda15 changed")

    backup_start_lba = total_lbas - BACKUP_GPT_SECTORS
    bak_part_lba = struct.unpack_from("<Q", bak_raw, len(bak_raw) - SECTOR_BYTES + 72)[0]
    bak_tbl_off = (bak_part_lba - backup_start_lba) * SECTOR_BYTES

    pri_mut = bytearray(pri_raw)
    bak_mut = bytearray(bak_raw)
    pri_mut[2 * SECTOR_BYTES : 2 * SECTOR_BYTES + len(table)] = table
    bak_mut[bak_tbl_off : bak_tbl_off + len(table)] = table

    tbl_crc = zlib.crc32(table) & 0xFFFFFFFF
    for region, hdr_off in ((pri_mut, SECTOR_BYTES), (bak_mut, len(bak_mut) - SECTOR_BYTES)):
        struct.pack_into("<I", region, hdr_off + 88, tbl_crc)
        struct.pack_into("<I", region, hdr_off + 16, 0)
        hdr_crc = zlib.crc32(region[hdr_off : hdr_off + 92]) & 0xFFFFFFFF
        struct.pack_into("<I", region, hdr_off + 16, hdr_crc)

    pri_after = bytes(pri_mut)
    bak_after = bytes(bak_mut)
    verify_gpt_crc(pri_after, bak_after, total_lbas)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "gpt-primary.before.bin").write_bytes(pri_raw)
    (out_dir / "gpt-backup.before.bin").write_bytes(bak_raw)
    (out_dir / "gpt-primary.linux.bin").write_bytes(pri_after)
    (out_dir / "gpt-backup.linux.bin").write_bytes(bak_after)

    write_gpt_xml(out_dir / "rawprogram0_gpt_apply.xml", "gpt-primary.linux.bin", "gpt-backup.linux.bin", backup_start_lba, total_lbas)
    write_gpt_xml(out_dir / "rawprogram0_gpt_restore.xml", "gpt-primary.before.bin", "gpt-backup.before.bin", backup_start_lba, total_lbas)

    new_sda16_bytes = (new_sda16_last - sda16_first + 1) * SECTOR_BYTES
    margin_bytes = margin_mib * 1024 * 1024
    safe_f2fs_bytes = ((new_sda16_bytes - margin_bytes) // SECTOR_BYTES) * SECTOR_BYTES
    esp_bytes = esp_sectors * SECTOR_BYTES
    root_bytes = root_sectors * SECTOR_BYTES

    plan = {
        "schema": 1,
        "sector_bytes": SECTOR_BYTES,
        "total_disk_4k_lbas": total_lbas,
        "first_usable_4k": first_usable,
        "last_usable_4k": last_usable,
        "backup_start_4k_lba": backup_start_lba,
        "sda16_userdata": {
            "name": "userdata",
            "first_4k": sda16_first,
            "old_last_4k": sda16_last,
            "new_last_4k": new_sda16_last,
            "old_bytes": (sda16_last - sda16_first + 1) * SECTOR_BYTES,
            "new_bytes": new_sda16_bytes,
            "new_gib": round(new_sda16_bytes / (1024**3), 3),
            "safe_f2fs_shrink_bytes": safe_f2fs_bytes,
            "safe_f2fs_shrink_4k_blocks": safe_f2fs_bytes // SECTOR_BYTES,
        },
        "sda17_linux_esp": {
            "name": "linux_esp",
            "first_4k": esp_first,
            "last_4k": esp_last,
            "sectors_4k": esp_sectors,
            "bytes": esp_bytes,
            "mib": esp_mib,
        },
        "sda18_linxroot": {
            "name": "linxroot",
            "first_4k": root_first,
            "last_4k": root_last,
            "sectors_4k": root_sectors,
            "bytes": root_bytes,
            "gib": round(root_bytes / (1024**3), 3),
        },
        "sha256": {
            "gpt-primary.before.bin": sha256_bytes(pri_raw),
            "gpt-backup.before.bin": sha256_bytes(bak_raw),
            "gpt-primary.linux.bin": sha256_bytes(pri_after),
            "gpt-backup.linux.bin": sha256_bytes(bak_after),
        },
    }
    (out_dir / "linux-gpt-plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--primary", type=Path, required=True, help="Backed-up LUN0 primary GPT (24 KiB)")
    ap.add_argument("--backup", type=Path, required=True, help="Backed-up LUN0 backup GPT (20 KiB)")
    ap.add_argument("--out-dir", type=Path, required=True, help="Directory for generated GPT files, JSON plan, and XMLs")
    ap.add_argument("--linux-gib", type=int, default=150, help="Total GiB allocated for linux_esp + linxroot (default: 150)")
    ap.add_argument("--esp-mib", type=int, default=256, help="Size in MiB for sda17 linux_esp (default: 256)")
    ap.add_argument("--margin-mib", type=int, default=16, help="Safety margin in MiB below new userdata end for f2fs-shrink (default: 16)")
    args = ap.parse_args(argv)
    try:
        plan = plan_gpt(args.primary, args.backup, args.out_dir, args.linux_gib, args.esp_mib, args.margin_mib)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(plan, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
