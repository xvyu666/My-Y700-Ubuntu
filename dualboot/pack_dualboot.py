#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline TB321FU single-partition boot_a packer & pure-Python AVB verifier.

Subcommands:
  inspect    Inspect a dumped boot_a.img / vbmeta_a.img AVB chain in pure Python.
  build-stub Compile dualboot/stub into a 64 KiB relocation-free ARM64 stub.bin.
  pack       Combine 64 KiB stub + Kubuntu UEFI payload + LZ4 Android kernel
             into a 96 MiB Boot v4 boot_a image (with optional avbtool signing
             and strict post-sign RSA-4096 + live vbmeta_a verification).
  verify     Independent pure-Python verification of AVBf footer, AVB0 header,
             SHA256_RSA4096 signature, HashDescriptor payload digest, and
             optional verbatim public-key presence inside live vbmeta_a.img.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

BOOT_PART_BYTES = 100_663_296  # 96.00 MiB (0x6000000)
STUB_TOTAL_BYTES = 0x10000     # 64 KiB
MANIFEST_OFFSET = 0xFC00
MANIFEST_BYTES = 72
DB_MANIFEST_MAGIC = 0x3130424432334254  # "TB32DB01" LE
DB_MANIFEST_VERSION = 1
DEFAULT_BOOT_A_START_SECTOR = 112006    # LUN4 sde11 on reference TB321FU (4K LBA)
AOSP_TESTKEY_SHA1 = "2597c218aae470a130f61162feaae70afd97f011"
PKCS1_SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")

ALGO_NAMES = {
    0: "NONE",
    1: "SHA256_RSA2048",
    2: "SHA256_RSA4096",
    3: "SHA256_RSA8192",
    4: "SHA512_RSA2048",
    5: "SHA512_RSA4096",
    6: "SHA512_RSA8192",
}


def align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_avb_vbmeta(vb: bytes) -> dict:
    if len(vb) < 256 or vb[:4] != b"AVB0":
        raise ValueError("Missing AVB0 header magic")
    auth_sz, aux_sz = struct.unpack_from(">QQ", vb, 12)
    algo = struct.unpack_from(">I", vb, 28)[0]
    hash_off, hash_sz, sig_off, sig_sz = struct.unpack_from(">QQQQ", vb, 32)
    pub_off, pub_sz = struct.unpack_from(">QQ", vb, 64)
    desc_off, desc_sz = struct.unpack_from(">QQ", vb, 96)
    rb_idx = struct.unpack_from(">Q", vb, 112)[0]
    if 256 + auth_sz + aux_sz > len(vb):
        raise ValueError("Truncated AVB0 authentication or auxiliary block")

    hdr_block = vb[:256]
    auth_block = vb[256 : 256 + auth_sz]
    aux_block = vb[256 + auth_sz : 256 + auth_sz + aux_sz]
    pubkey = aux_block[pub_off : pub_off + pub_sz] if pub_sz else b""
    return {
        "algorithm_id": algo,
        "algorithm": ALGO_NAMES.get(algo, f"UNKNOWN({algo})"),
        "rollback_index": rb_idx,
        "hdr_block": hdr_block,
        "auth_block": auth_block,
        "aux_block": aux_block,
        "hash_off": hash_off,
        "hash_sz": hash_sz,
        "sig_off": sig_off,
        "sig_sz": sig_sz,
        "pubkey": pubkey,
        "pubkey_sha1": hashlib.sha1(pubkey).hexdigest() if pubkey else None,
        "desc_off": desc_off,
        "desc_sz": desc_sz,
    }


def parse_descriptors(aux_block: bytes, desc_off: int, desc_sz: int) -> tuple[list[dict], list[dict], dict[str, str]]:
    hashes: list[dict] = []
    chains: list[dict] = []
    props: dict[str, str] = {}
    pos = desc_off
    end = desc_off + desc_sz
    while pos + 16 <= end:
        tag, nbytes = struct.unpack_from(">QQ", aux_block, pos)
        body = aux_block[pos + 16 : pos + 16 + nbytes]
        if tag == 0 and len(body) >= 16:  # Property descriptor
            klen, vlen = struct.unpack_from(">QQ", body, 0)
            k = body[16 : 16 + klen].decode("utf-8", errors="replace")
            v = body[16 + klen + 1 : 16 + klen + 1 + vlen].decode("utf-8", errors="replace")
            props[k] = v
        elif tag == 2 and len(body) >= 116:  # Hash descriptor
            img_sz = struct.unpack_from(">Q", body, 0)[0]
            h_algo = body[8:40].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            pname_len, salt_len, dig_len = struct.unpack_from(">III", body, 40)
            off = 40 + 12 + 4 + 60
            pname = body[off : off + pname_len].decode("ascii", errors="replace")
            salt = body[off + pname_len : off + pname_len + salt_len]
            digest = body[off + pname_len + salt_len : off + pname_len + salt_len + dig_len]
            hashes.append({
                "partition_name": pname,
                "image_size": img_sz,
                "hash_algorithm": h_algo,
                "salt": salt,
                "digest": digest,
            })
        elif tag == 4 and len(body) >= 16:  # Chain partition descriptor
            rb_loc, pname_len, key_len = struct.unpack_from(">III", body, 0)
            off = 12 + 64
            pname = body[off : off + pname_len].decode("ascii", errors="replace")
            key = body[off + pname_len : off + pname_len + key_len]
            chains.append({
                "partition_name": pname,
                "rollback_index_location": rb_loc,
                "pubkey": key,
                "pubkey_sha1": hashlib.sha1(key).hexdigest(),
            })
        pos += 16 + nbytes
    return hashes, chains, props


def inspect_avb(boot_path: Path | None, vbmeta_path: Path | None) -> dict:
    report: dict = {}
    boot_pubkey: bytes | None = None
    if boot_path is not None:
        img = boot_path.read_bytes()
        if len(img) < 4096 or img[:8] != b"ANDROID!":
            raise ValueError("boot image missing ANDROID! magic")
        hdr_ver = struct.unpack_from("<I", img, 40)[0]
        ksize = struct.unpack_from("<I", img, 8)[0]
        footer = img[-64:]
        boot_info: dict = {
            "size_bytes": len(img),
            "header_version": hdr_ver,
            "kernel_size": ksize,
            "has_avb_footer": footer[:4] == b"AVBf",
        }
        if footer[:4] == b"AVBf":
            orig_sz, vb_off, vb_sz = struct.unpack_from(">QQQ", footer, 12)
            meta = parse_avb_vbmeta(img[vb_off : vb_off + vb_sz])
            hashes, _, props = parse_descriptors(meta["aux_block"], meta["desc_off"], meta["desc_sz"])
            boot_pubkey = meta["pubkey"]
            boot_info.update({
                "original_image_size": orig_sz,
                "algorithm": meta["algorithm"],
                "rollback_index": meta["rollback_index"],
                "pubkey_sha1": meta["pubkey_sha1"],
                "matches_aosp_testkey": meta["pubkey_sha1"] == AOSP_TESTKEY_SHA1,
                "hash_partitions": [h["partition_name"] for h in hashes],
                "properties": props,
            })
        report["boot"] = boot_info

    if vbmeta_path is not None:
        vb_raw = vbmeta_path.read_bytes()
        meta = parse_avb_vbmeta(vb_raw)
        _, chains, _ = parse_descriptors(meta["aux_block"], meta["desc_off"], meta["desc_sz"])
        boot_chain = next((c for c in chains if c["partition_name"] == "boot"), None)
        vb_info: dict = {
            "size_bytes": len(vb_raw),
            "algorithm": meta["algorithm"],
            "rollback_index": meta["rollback_index"],
            "pubkey_sha1": meta["pubkey_sha1"],
            "matches_aosp_testkey": meta["pubkey_sha1"] == AOSP_TESTKEY_SHA1,
            "chain_partitions": {c["partition_name"]: c["pubkey_sha1"] for c in chains},
        }
        if boot_chain:
            vb_info["boot_chain_pubkey_sha1"] = boot_chain["pubkey_sha1"]
            vb_info["boot_chain_matches_aosp_testkey"] = boot_chain["pubkey_sha1"] == AOSP_TESTKEY_SHA1
        if boot_pubkey is not None:
            vb_info["boot_pubkey_in_vbmeta"] = boot_pubkey in vb_raw
        report["vbmeta"] = vb_info

    return report


def verify_avb_rsa4096(
    signed_img_path: Path,
    vbmeta_path: Path | None = None,
    expected_pubkey_sha1: str | None = None,
    expected_rollback: int | None = None,
    partition_size: int | None = BOOT_PART_BYTES,
) -> dict:
    """Strict pure-Python verification of AVBf footer, RSA-4096 signature,
    HashDescriptor payload digest, and optional live vbmeta_a pubkey match.
    """
    img = signed_img_path.read_bytes()
    if partition_size is not None and len(img) != partition_size:
        raise ValueError(f"Signed image must be {partition_size} B, got {len(img)} B")
    footer = img[-64:]
    if footer[:4] != b"AVBf":
        raise ValueError("Missing AVBf footer magic")
    orig_sz, vb_off, vb_sz = struct.unpack_from(">QQQ", footer, 12)
    meta = parse_avb_vbmeta(img[vb_off : vb_off + vb_sz])

    if meta["algorithm_id"] != 2:
        raise ValueError(f"Expected SHA256_RSA4096 (algo=2), got {meta['algorithm']}")
    if expected_rollback is not None and meta["rollback_index"] != expected_rollback:
        raise ValueError(f"Rollback index mismatch: got {meta['rollback_index']}, expected {expected_rollback}")

    pubkey = meta["pubkey"]
    pub_sha1 = meta["pubkey_sha1"]
    if expected_pubkey_sha1 is not None and pub_sha1 != expected_pubkey_sha1.lower():
        raise ValueError(f"Pubkey SHA-1 mismatch: got {pub_sha1}, expected {expected_pubkey_sha1}")

    vbmeta_checked = False
    if vbmeta_path is not None:
        live_vb = vbmeta_path.read_bytes()
        if pubkey not in live_vb:
            raise ValueError("Boot AVB public key NOT found verbatim in supplied vbmeta_a image")
        vbmeta_checked = True

    calc_hash = hashlib.sha256(meta["hdr_block"] + meta["aux_block"]).digest()
    stored_hash = meta["auth_block"][meta["hash_off"] : meta["hash_off"] + meta["hash_sz"]]
    if calc_hash != stored_hash:
        raise ValueError("AVB header+aux SHA-256 hash mismatch")

    if len(pubkey) < 8 + 512:
        raise ValueError("Truncated RSA-4096 AVB public key")
    num_bits = struct.unpack_from(">I", pubkey, 0)[0]
    if num_bits != 4096:
        raise ValueError(f"Expected 4096-bit RSA key, got {num_bits}")
    modulus = int.from_bytes(pubkey[8 : 8 + 512], "big")
    sig_bytes = meta["auth_block"][meta["sig_off"] : meta["sig_off"] + meta["sig_sz"]]
    if len(sig_bytes) != 512:
        raise ValueError(f"Expected 512-byte RSA-4096 signature, got {len(sig_bytes)}")
    em = pow(int.from_bytes(sig_bytes, "big"), 65537, modulus).to_bytes(512, "big")
    expected_em = b"\x00\x01" + b"\xff" * (512 - 3 - len(PKCS1_SHA256_PREFIX) - 32) + b"\x00" + PKCS1_SHA256_PREFIX + calc_hash
    if em != expected_em:
        raise ValueError("RSA-4096 PKCS#1 v1.5 signature verification FAILED")

    hashes, _, props = parse_descriptors(meta["aux_block"], meta["desc_off"], meta["desc_sz"])
    boot_desc = next((h for h in hashes if h["partition_name"] == "boot"), None)
    if boot_desc is None:
        raise ValueError("Missing AVB HashDescriptor for partition 'boot'")
    if boot_desc["image_size"] != orig_sz or boot_desc["hash_algorithm"] != "sha256":
        raise ValueError("HashDescriptor image size or hash algorithm mismatch")
    real_digest = hashlib.sha256(boot_desc["salt"] + img[:orig_sz]).digest()
    if real_digest != boot_desc["digest"]:
        raise ValueError("Boot payload HashDescriptor SHA-256 digest mismatch")

    return {
        "verified": True,
        "image": signed_img_path.name,
        "size_bytes": len(img),
        "original_image_size": orig_sz,
        "algorithm": meta["algorithm"],
        "rollback_index": meta["rollback_index"],
        "pubkey_sha1": pub_sha1,
        "matches_aosp_testkey": pub_sha1 == AOSP_TESTKEY_SHA1,
        "vbmeta_chain_verified": vbmeta_checked,
        "properties": props,
        "image_sha256": sha256_bytes(img),
    }


def extract_kubuntu_uefi(kubuntu_boot_path: Path) -> bytes:
    kboot = kubuntu_boot_path.read_bytes()
    if len(kboot) < 4096 or kboot[:8] != b"ANDROID!":
        raise ValueError("Kubuntu boot.img missing ANDROID! magic")
    ksize = struct.unpack_from("<I", kboot, 8)[0]
    raw_kernel = kboot[4096 : 4096 + ksize]
    uefi = gzip.decompress(raw_kernel) if raw_kernel[:2] == b"\x1f\x8b" else raw_kernel
    if len(uefi) < 64 or uefi[56:60] != b"ARMd":
        raise ValueError("Extracted Kubuntu UEFI payload missing ARM64 'ARMd' magic at offset 56")
    pad = align_up(len(uefi), 16) - len(uefi)
    return uefi + (b"\x00" * pad)


def compress_lz4_frame(raw: bytes) -> bytes:
    try:
        import lz4.frame  # type: ignore
        return lz4.frame.compress(raw, compression_level=9, content_checksum=False)
    except ImportError:
        pass
    lz4_bin = shutil.which("lz4")
    if not lz4_bin:
        raise RuntimeError("Neither Python 'lz4' package nor 'lz4' CLI is available to compress the Android kernel")
    proc = subprocess.run([lz4_bin, "-9", "-c", "--no-frame-crc"], input=raw, capture_output=True, check=True)
    return proc.stdout


def extract_android_kernel(android_boot_path: Path) -> tuple[bytes, bytes, int]:
    img = android_boot_path.read_bytes()
    if len(img) < 4096 or img[:8] != b"ANDROID!":
        raise ValueError("Android boot image missing ANDROID! magic")
    hdr_ver = struct.unpack_from("<I", img, 40)[0]
    if hdr_ver != 4:
        raise ValueError(f"Expected Android Boot v4 header, got v{hdr_ver}")
    ksize = struct.unpack_from("<I", img, 8)[0]
    rsize = struct.unpack_from("<I", img, 12)[0]
    if rsize != 0:
        raise ValueError(f"Expected ramdisk_size=0 in GKI Boot v4 image, got {rsize}")
    raw_kernel = img[4096 : 4096 + ksize]
    if len(raw_kernel) < 64 or raw_kernel[56:60] != b"ARMd":
        raise ValueError("Android kernel missing ARM64 'ARMd' magic at offset 56")
    return img[:4096], raw_kernel, zlib.crc32(raw_kernel) & 0xFFFFFFFF


def build_stub(stub_dir: Path, out_path: Path) -> dict:
    for tool in ("clang", "ld.lld", "llvm-objcopy", "llvm-readelf"):
        if not shutil.which(tool):
            raise RuntimeError(f"Required toolchain binary not found in PATH: {tool}")
    cflags = [
        "--target=aarch64-none-elf",
        "-ffreestanding",
        "-fno-builtin",
        "-fno-stack-protector",
        "-fno-asynchronous-unwind-tables",
        "-fno-unwind-tables",
        "-fpie",
        "-fvisibility=hidden",
        "-mgeneral-regs-only",
        "-mstrict-align",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
    ]
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        start_o = work / "start.o"
        main_o = work / "main.o"
        stub_elf = work / "stub.elf"
        stub_raw = work / "stub.raw"
        subprocess.run(["clang", *cflags, "-c", str(stub_dir / "start.S"), "-o", str(start_o)], check=True)
        subprocess.run(["clang", *cflags, "-c", str(stub_dir / "main.c"), "-o", str(main_o)], check=True)
        subprocess.run(
            ["ld.lld", "-T", str(stub_dir / "stub.ld"), "--gc-sections", "-nostdlib", "--no-dynamic-linker", "-o", str(stub_elf), str(start_o), str(main_o)],
            check=True,
        )
        rel_out = subprocess.check_output(["llvm-readelf", "-r", str(stub_elf)], text=True)
        if "R_AARCH64_" in rel_out:
            raise RuntimeError("Compiled stub ELF contains relocations (must be pure PC-relative)")
        subprocess.run(["llvm-objcopy", "-O", "binary", str(stub_elf), str(stub_raw)], check=True)
        raw = stub_raw.read_bytes()
        if len(raw) > MANIFEST_OFFSET:
            raise RuntimeError(f"Compiled stub ({len(raw)} B) exceeds 0xFC00 ({MANIFEST_OFFSET} B) limit")
        if raw[56:60] != b"ARMd":
            raise RuntimeError("Compiled stub missing ARM64 'ARMd' magic")
        padded = raw + b"\x00" * (MANIFEST_OFFSET - len(raw))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(padded)
        return {"stub": out_path.name, "code_bytes": len(raw), "padded_bytes": len(padded), "sha256": sha256_bytes(padded)}


def pack_dualboot(
    stub_bytes: bytes,
    kubuntu_boot: Path,
    android_boot: Path,
    out_path: Path,
    default_os: str = "linux",
    timeout_ms: int = 3000,
    avbtool: Path | None = None,
    key: Path | None = None,
    rollback_index: int | None = None,
    vbmeta: Path | None = None,
    os_version: str | None = None,
    fingerprint: str | None = None,
    security_patch: str | None = None,
    xml_out: Path | None = None,
    boot_start_sector: int = DEFAULT_BOOT_A_START_SECTOR,
) -> dict:
    if len(stub_bytes) == STUB_TOTAL_BYTES:
        stub_code = stub_bytes[:MANIFEST_OFFSET]
    elif len(stub_bytes) <= MANIFEST_OFFSET:
        stub_code = stub_bytes + b"\x00" * (MANIFEST_OFFSET - len(stub_bytes))
    else:
        raise ValueError(f"Stub binary must be <= {MANIFEST_OFFSET} B (or exact {STUB_TOTAL_BYTES} B), got {len(stub_bytes)} B")
    if stub_code[56:60] != b"ARMd":
        raise ValueError("Stub binary missing ARM64 'ARMd' magic at offset 56")

    k_uefi = extract_kubuntu_uefi(kubuntu_boot)
    hdr_page_raw, android_raw, android_crc = extract_android_kernel(android_boot)
    android_lz4 = compress_lz4_frame(android_raw)
    if android_lz4[:4] != b"\x04\x22\x4d\x18":
        raise RuntimeError("Compressed Android kernel is not a valid LZ4 frame")

    linux_off = STUB_TOTAL_BYTES
    linux_sz = len(k_uefi)
    android_off = align_up(linux_off + linux_sz, 0x1000)
    def_id = 0 if default_os == "linux" else 1

    man_body = struct.pack(
        "<QIIIIQQQQQI",
        DB_MANIFEST_MAGIC,
        DB_MANIFEST_VERSION,
        def_id,
        timeout_ms,
        0,
        linux_off,
        linux_sz,
        android_off,
        len(android_lz4),
        len(android_raw),
        android_crc,
    )
    manifest = man_body + struct.pack("<I", zlib.crc32(man_body) & 0xFFFFFFFF)
    assert len(manifest) == MANIFEST_BYTES

    kernel_blob = bytearray(android_off + len(android_lz4))
    kernel_blob[0:MANIFEST_OFFSET] = stub_code
    kernel_blob[MANIFEST_OFFSET : MANIFEST_OFFSET + MANIFEST_BYTES] = manifest
    kernel_blob[linux_off : linux_off + linux_sz] = k_uefi
    kernel_blob[android_off : android_off + len(android_lz4)] = android_lz4
    total_kernel_sz = align_up(len(kernel_blob), 4096)
    kernel_blob.extend(b"\x00" * (total_kernel_sz - len(kernel_blob)))
    struct.pack_into("<Q", kernel_blob, 16, total_kernel_sz)

    hdr_page = bytearray(hdr_page_raw)
    struct.pack_into("<I", hdr_page, 8, len(kernel_blob))
    unsigned_img = bytes(hdr_page) + bytes(kernel_blob)
    if len(unsigned_img) >= BOOT_PART_BYTES - 65536:
        raise ValueError(f"Combined dual-boot payload ({len(unsigned_img)} B) exceeds 96 MiB boot_a partition budget")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    signed = False
    verify_result = None

    if avbtool or key:
        if not (avbtool and key and rollback_index is not None):
            raise ValueError("Signing requires --avbtool, --key, and --rollback-index together")
        # Stage in a pure-ASCII temp dir to avoid OpenSSL non-ASCII path issues on Windows
        with tempfile.TemporaryDirectory(prefix="tb321fu_avb_") as td:
            tdir = Path(td)
            t_img = tdir / "boot_dualboot.img"
            t_key = tdir / "signing_key.pem"
            t_avb = tdir / "avbtool.py"
            t_img.write_bytes(unsigned_img)
            shutil.copyfile(key, t_key)
            shutil.copyfile(avbtool, t_avb)
            cmd = [
                sys.executable,
                str(t_avb),
                "add_hash_footer",
                "--image", str(t_img),
                "--partition_size", str(BOOT_PART_BYTES),
                "--partition_name", "boot",
                "--key", str(t_key),
                "--algorithm", "SHA256_RSA4096",
                "--salt", os.urandom(32).hex(),
                "--rollback_index", str(rollback_index),
            ]
            if os_version:
                cmd += ["--prop", f"com.android.build.boot.os_version:{os_version}"]
            if fingerprint:
                cmd += ["--prop", f"com.android.build.boot.fingerprint:{fingerprint}"]
            if security_patch:
                cmd += ["--prop", f"com.android.build.boot.security_patch:{security_patch}"]
            subprocess.run(cmd, check=True)
            shutil.copyfile(t_img, out_path)
        signed = True
        verify_result = verify_avb_rsa4096(out_path, vbmeta_path=vbmeta, expected_rollback=rollback_index)
    else:
        out_path.write_bytes(unsigned_img)

    if xml_out is not None:
        xml_text = (
            '<?xml version="1.0" ?>\n'
            '<data>\n'
            f'  <program SECTOR_SIZE_IN_BYTES="4096" file_sector_offset="0" filename="{out_path.name}" '
            f'label="boot_a" num_partition_sectors="24576" physical_partition_number="4" '
            f'start_sector="{boot_start_sector}"/>\n'
            '</data>\n'
        )
        xml_out.parent.mkdir(parents=True, exist_ok=True)
        xml_out.write_text(xml_text, encoding="utf-8")

    return {
        "output": out_path.name,
        "signed": signed,
        "payload_bytes": len(unsigned_img),
        "final_bytes": out_path.stat().st_size,
        "default_os": default_os,
        "timeout_ms": timeout_ms,
        "linux_uefi_bytes": linux_sz,
        "android_raw_bytes": len(android_raw),
        "android_lz4_bytes": len(android_lz4),
        "android_crc32": f"{android_crc:#010x}",
        "output_sha256": sha256_bytes(out_path.read_bytes()),
        "avb_verification": verify_result,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Read-only AVB inspection of dumped boot_a.img / vbmeta_a.img")
    p_ins.add_argument("--boot", type=Path, help="Dumped Android boot_a.img")
    p_ins.add_argument("--vbmeta", type=Path, help="Dumped Android vbmeta_a.img")

    p_stub = sub.add_parser("build-stub", help="Compile dualboot/stub C/ASM source into 64 KiB stub.bin")
    p_stub.add_argument("--stub-dir", type=Path, default=Path(__file__).resolve().parent / "stub")
    p_stub.add_argument("--out", type=Path, required=True)

    p_pack = sub.add_parser("pack", help="Pack single-partition Boot v4 dual-boot boot_a image")
    p_pack.add_argument("--stub", type=Path, required=True, help="Compiled 64 KiB stub.bin")
    p_pack.add_argument("--kubuntu-boot", type=Path, required=True, help="Extracted Kubuntu boot.img")
    p_pack.add_argument("--android-boot", type=Path, required=True, help="Dumped Android boot_a.img (stock or Root)")
    p_pack.add_argument("--out", type=Path, required=True, help="Output boot_a image path")
    p_pack.add_argument("--default-os", choices=["linux", "android"], default="linux")
    p_pack.add_argument("--timeout-ms", type=int, default=3000)
    p_pack.add_argument("--avbtool", type=Path, help="Optional path to AOSP avbtool.py for AVB signing")
    p_pack.add_argument("--key", type=Path, help="Optional RSA-4096 PEM key for AVB signing")
    p_pack.add_argument("--rollback-index", type=int, help="Rollback index matching your device's stock boot_a")
    p_pack.add_argument("--vbmeta", type=Path, help="Optional live vbmeta_a.img for post-sign chain verification")
    p_pack.add_argument("--os-version", type=str)
    p_pack.add_argument("--fingerprint", type=str)
    p_pack.add_argument("--security-patch", type=str)
    p_pack.add_argument("--xml-out", type=Path, help="Optional output path for rawprogram4_boot_a.xml")
    p_pack.add_argument("--boot-start-sector", type=int, default=DEFAULT_BOOT_A_START_SECTOR)

    p_ver = sub.add_parser("verify", help="Independent pure-Python AVB RSA-4096 verification")
    p_ver.add_argument("--image", type=Path, required=True, help="Signed 96 MiB boot_a image")
    p_ver.add_argument("--vbmeta", type=Path, help="Optional live vbmeta_a.img to verify pubkey chain")
    p_ver.add_argument("--expected-pubkey-sha1", type=str, help="Expected AVB pubkey SHA-1")
    p_ver.add_argument("--expected-rollback", type=int, help="Expected rollback_index")
    p_ver.add_argument("--partition-size", type=int, default=BOOT_PART_BYTES)

    args = ap.parse_args(argv)
    try:
        if args.cmd == "inspect":
            if not args.boot and not args.vbmeta:
                ap.error("inspect requires at least --boot or --vbmeta")
            res = inspect_avb(args.boot, args.vbmeta)
        elif args.cmd == "build-stub":
            res = build_stub(args.stub_dir, args.out)
        elif args.cmd == "pack":
            res = pack_dualboot(
                stub_bytes=args.stub.read_bytes(),
                kubuntu_boot=args.kubuntu_boot,
                android_boot=args.android_boot,
                out_path=args.out,
                default_os=args.default_os,
                timeout_ms=args.timeout_ms,
                avbtool=args.avbtool,
                key=args.key,
                rollback_index=args.rollback_index,
                vbmeta=args.vbmeta,
                os_version=args.os_version,
                fingerprint=args.fingerprint,
                security_patch=args.security_patch,
                xml_out=args.xml_out,
                boot_start_sector=args.boot_start_sector,
            )
        else:
            res = verify_avb_rsa4096(
                signed_img_path=args.image,
                vbmeta_path=args.vbmeta,
                expected_pubkey_sha1=args.expected_pubkey_sha1,
                expected_rollback=args.expected_rollback,
                partition_size=args.partition_size,
            )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
