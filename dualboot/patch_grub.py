#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline GRUB ESP image patcher for TB321FU Android + Kubuntu dual-boot.

Upstream TB321FU Kubuntu images mount PARTLABEL=userdata (which collides with
Android's /data partition). Because 'userdata' and 'linxroot' are both exact
8-byte ASCII strings, this script performs a length-preserving replacement
across the FAT32 ESP image (including QCOMRAMP.EFI embedded ustar entries)
without altering file size or internal offsets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_ESP_BYTES = 256 * 1024 * 1024


def patch_grub_image(src: Path, dst: Path, expected_bytes: int | None = DEFAULT_ESP_BYTES) -> dict:
    src_resolved = src.resolve()
    dst_resolved = dst.resolve()
    if src_resolved == dst_resolved:
        raise ValueError("Refusing to overwrite source image in place; specify a different --out path")

    raw = src.read_bytes()
    if expected_bytes is not None and len(raw) != expected_bytes:
        raise ValueError(f"Expected {expected_bytes} B GRUB ESP image, got {len(raw)} B")
    if len(raw) < 512 or raw[510:512] != b"\x55\xaa":
        raise ValueError("Input image is missing FAT boot sector signature 0x55AA")

    n_partlabel = raw.count(b"PARTLABEL=userdata")
    n_rootvar = raw.count(b"root_partlabel=userdata")
    if n_partlabel == 0 and n_rootvar == 0:
        raise ValueError("No PARTLABEL=userdata or root_partlabel=userdata entries found in source image")

    patched = raw.replace(b"PARTLABEL=userdata", b"PARTLABEL=linxroot")
    patched = patched.replace(b"root_partlabel=userdata", b"root_partlabel=linxroot")

    if len(patched) != len(raw):
        raise RuntimeError("Patched image size changed unexpectedly")
    if patched.count(b"PARTLABEL=userdata") != 0 or patched.count(b"root_partlabel=userdata") != 0:
        raise RuntimeError("Unpatched userdata references remain")

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(patched)
    return {
        "source": src.name,
        "output": dst.name,
        "size_bytes": len(patched),
        "replaced_partlabel": n_partlabel,
        "replaced_root_partlabel": n_rootvar,
        "has_ustar": b"ustar" in patched,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "output_sha256": hashlib.sha256(patched).hexdigest(),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="src", type=Path, required=True, help="Original extracted grub.img")
    ap.add_argument("--out", dest="dst", type=Path, required=True, help="Output patched grub_linxroot.img")
    ap.add_argument(
        "--expected-bytes",
        type=int,
        default=DEFAULT_ESP_BYTES,
        help="Expected image size in bytes (0 to skip size check; default: 268435456 = 256 MiB)",
    )
    args = ap.parse_args(argv)
    try:
        expected = None if args.expected_bytes == 0 else args.expected_bytes
        result = patch_grub_image(args.src, args.dst, expected)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
