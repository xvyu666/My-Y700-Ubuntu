import gzip
import hashlib
import json
import struct
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "dualboot"))

import pack_dualboot
import patch_grub
import plan_gpt
import stage_9008


def make_synthetic_stock_gpt(total_lbas: int = 123_365_376) -> tuple[bytes, bytes]:
    sec = 4096
    num_parts = 32
    ent_sz = 128
    first_usable = 6
    last_usable = total_lbas - 6
    backup_lba = total_lbas - 1
    backup_part_lba = total_lbas - 5

    table = bytearray(num_parts * ent_sz)
    cur = first_usable
    for i in range(15):
        end = cur + 240_872
        table[i * ent_sz : (i + 1) * ent_sz] = plan_gpt.make_entry(
            uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4"),
            uuid.uuid5(uuid.NAMESPACE_DNS, f"part-{i + 1}"),
            cur,
            end,
            f"syspart{i + 1}",
        )
        cur = end + 1
    # sda16 userdata fills the rest up to last_usable
    sda16_first = 3_613_096
    table[15 * ent_sz : 16 * ent_sz] = plan_gpt.make_entry(
        uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4"),
        uuid.uuid5(uuid.NAMESPACE_DNS, "userdata"),
        sda16_first,
        last_usable,
        "userdata",
    )
    tbl_crc = zlib.crc32(table) & 0xFFFFFFFF

    def build_hdr(my_lba: int, alt_lba: int, part_lba: int) -> bytes:
        hdr = bytearray(92)
        hdr[0:8] = b"EFI PART"
        struct.pack_into("<II", hdr, 8, 0x00010000, 92)
        struct.pack_into("<QQQQ", hdr, 24, my_lba, alt_lba, first_usable, last_usable)
        hdr[56:72] = uuid.uuid5(uuid.NAMESPACE_DNS, "disk-lun0").bytes_le
        struct.pack_into("<QIII", hdr, 72, part_lba, num_parts, ent_sz, tbl_crc)
        struct.pack_into("<I", hdr, 16, zlib.crc32(hdr) & 0xFFFFFFFF)
        return bytes(hdr)

    pri = bytearray(6 * sec)
    pri[sec : sec + 92] = build_hdr(1, backup_lba, 2)
    pri[2 * sec : 2 * sec + len(table)] = table

    bak = bytearray(5 * sec)
    bak[0 : len(table)] = table
    bak[4 * sec : 4 * sec + 92] = build_hdr(backup_lba, 1, backup_part_lba)
    return bytes(pri), bytes(bak)


def make_synthetic_rsa4096_signed_boot(payload: bytes, part_size: int = 1024 * 1024, rollback: int = 1770249600) -> tuple[bytes, bytes, str]:
    # Exact 4096-bit product of distinct Mersenne primes (M15..M5)
    primes = [
        ((1 << 1279) - 1, 1),
        ((1 << 607) - 1, 2),
        ((1 << 521) - 1, 2),
        ((1 << 127) - 1, 3),
        ((1 << 89) - 1, 1),
        ((1 << 61) - 1, 1),
        ((1 << 17) - 1, 1),
        ((1 << 13) - 1, 1),
    ]
    n = 1
    phi = 1
    for p, k in primes:
        n *= p**k
        phi *= (p ** (k - 1)) * (p - 1)
    assert n.bit_length() == 4096, f"Expected 4096 bits, got {n.bit_length()}"
    e = 65537
    d = pow(e, -1, phi)

    pubkey = struct.pack(">II", 4096, 0) + n.to_bytes(512, "big") + (b"\x00" * 512)
    pub_sha1 = hashlib.sha1(pubkey).hexdigest()

    salt = b"\xab" * 32
    digest = hashlib.sha256(salt + payload).digest()
    pname = b"boot"
    desc_body = (
        struct.pack(">Q", len(payload))
        + b"sha256".ljust(32, b"\x00")
        + struct.pack(">IIII", len(pname), len(salt), len(digest), 0)
        + (b"\x00" * 60)
        + pname
        + salt
        + digest
    )
    pad_desc = (-len(desc_body)) % 8
    desc_body += b"\x00" * pad_desc
    desc = struct.pack(">QQ", 2, len(desc_body)) + desc_body

    aux_block = desc + pubkey
    aux_block += b"\x00" * ((-len(aux_block)) % 64)
    desc_off = 0
    pub_off = len(desc)

    auth_sz = 64 + 512
    auth_sz += (-auth_sz) % 64
    hdr = bytearray(256)
    hdr[0:4] = b"AVB0"
    struct.pack_into(">II", hdr, 4, 1, 0)
    struct.pack_into(">QQ", hdr, 12, auth_sz, len(aux_block))
    struct.pack_into(">I", hdr, 28, 2)  # SHA256_RSA4096
    struct.pack_into(">QQQQ", hdr, 32, 0, 32, 64, 512)
    struct.pack_into(">QQ", hdr, 64, pub_off, len(pubkey))
    struct.pack_into(">QQ", hdr, 96, desc_off, len(desc))
    struct.pack_into(">Q", hdr, 112, rollback)

    h = hashlib.sha256(bytes(hdr) + aux_block).digest()
    em = b"\x00\x01" + b"\xff" * (512 - 3 - len(pack_dualboot.PKCS1_SHA256_PREFIX) - 32) + b"\x00" + pack_dualboot.PKCS1_SHA256_PREFIX + h
    sig = pow(int.from_bytes(em, "big"), d, n).to_bytes(512, "big")
    auth_block = bytearray(auth_sz)
    auth_block[0:32] = h
    auth_block[64 : 64 + 512] = sig

    vbmeta_block = bytes(hdr) + bytes(auth_block) + aux_block
    vb_off = ((len(payload) + 4095) // 4096) * 4096
    out = bytearray(part_size)
    out[0 : len(payload)] = payload
    out[vb_off : vb_off + len(vbmeta_block)] = vbmeta_block

    footer = bytearray(64)
    footer[0:4] = b"AVBf"
    struct.pack_into(">II", footer, 4, 1, 0)
    struct.pack_into(">QQQ", footer, 12, len(payload), vb_off, len(vbmeta_block))
    out[-64:] = footer

    # Minimal synthetic live vbmeta_a containing the same pubkey in a chain descriptor
    live_vb = bytearray(4096)
    live_vb[0 : len(vbmeta_block)] = vbmeta_block
    return bytes(out), bytes(live_vb), pub_sha1


class DualBootTools(unittest.TestCase):
    def test_reference_json(self):
        ref = json.loads((ROOT / "dualboot/reference.json").read_text(encoding="utf-8"))
        self.assertEqual(ref["board"], "TB321FU")
        self.assertEqual(len(ref["kubuntu_release"]["archives_sha256"]), 4)
        for digest in ref["kubuntu_release"]["archives_sha256"].values():
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertRegex(ref["reference_firmware"]["avb_aosp_testkey_pubkey_sha1"], r"^[0-9a-f]{40}$")

    def test_plan_gpt_and_immutability(self):
        pri, bak = make_synthetic_stock_gpt()
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "pri.bin").write_bytes(pri)
            (d / "bak.bin").write_bytes(bak)
            plan = plan_gpt.plan_gpt(d / "pri.bin", d / "bak.bin", d / "out", linux_gib=150)

            self.assertEqual(plan["sda17_linux_esp"]["first_4k"], 84_043_520)
            self.assertEqual(plan["sda17_linux_esp"]["last_4k"], 84_109_055)
            self.assertEqual(plan["sda18_linxroot"]["first_4k"], 84_109_056)
            self.assertEqual(plan["sda18_linxroot"]["last_4k"], 123_365_119)
            self.assertEqual(plan["sda16_userdata"]["new_last_4k"], 84_043_519)

            new_pri = (d / "out/gpt-primary.linux.bin").read_bytes()
            new_bak = (d / "out/gpt-backup.linux.bin").read_bytes()
            # sda1..sda15 must be untouched byte-for-byte
            self.assertEqual(pri[8192 : 8192 + 15 * 128], new_pri[8192 : 8192 + 15 * 128])
            plan_gpt.verify_gpt_crc(new_pri, new_bak, 123_365_376)

            self.assertTrue((d / "out/rawprogram0_gpt_apply.xml").is_file())
            self.assertTrue((d / "out/rawprogram0_gpt_restore.xml").is_file())

            # Refuses overwriting already-split GPT
            with self.assertRaises(ValueError):
                plan_gpt.plan_gpt(d / "out/gpt-primary.linux.bin", d / "out/gpt-backup.linux.bin", d / "out2", linux_gib=150)

    def test_patch_grub(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "grub.img"
            dst = d / "grub_linxroot.img"
            buf = bytearray(64 * 1024)
            buf[510:512] = b"\x55\xaa"
            msg = b"ustar\x00linuxdirect /Image root=PARTLABEL=userdata rw root_partlabel=userdata"
            buf[4096 : 4096 + len(msg)] = msg
            src.write_bytes(buf)

            res = patch_grub.patch_grub_image(src, dst, expected_bytes=len(buf))
            self.assertEqual(res["replaced_partlabel"], 1)
            self.assertEqual(res["replaced_root_partlabel"], 1)
            self.assertTrue(res["has_ustar"])
            out_bytes = dst.read_bytes()
            self.assertEqual(len(out_bytes), len(buf))
            self.assertNotIn(b"PARTLABEL=userdata", out_bytes)
            self.assertIn(b"PARTLABEL=linxroot", out_bytes)
            self.assertIn(b"root_partlabel=linxroot", out_bytes)

            with self.assertRaises(ValueError):
                patch_grub.patch_grub_image(src, src, expected_bytes=len(buf))

    def test_pack_and_verify_avb_rsa4096(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Synthetic 64 KiB stub with ARMd magic at +56
            stub = bytearray(pack_dualboot.MANIFEST_OFFSET)
            stub[56:60] = b"ARMd"
            # Synthetic gzipped Kubuntu UEFI boot.img
            k_uefi = bytearray(8192)
            k_uefi[56:60] = b"ARMd"
            k_gz = gzip.compress(bytes(k_uefi))
            k_boot = bytearray(4096 + len(k_gz))
            k_boot[0:8] = b"ANDROID!"
            struct.pack_into("<I", k_boot, 8, len(k_gz))
            k_boot[4096 : 4096 + len(k_gz)] = k_gz
            (d / "kubuntu_boot.img").write_bytes(k_boot)

            # Synthetic Android Boot v4 boot_a.img
            a_kern = bytearray(12288)
            a_kern[56:60] = b"ARMd"
            a_boot = bytearray(4096 + len(a_kern))
            a_boot[0:8] = b"ANDROID!"
            struct.pack_into("<I", a_boot, 8, len(a_kern))
            struct.pack_into("<I", a_boot, 40, 4)
            a_boot[4096 : 4096 + len(a_kern)] = a_kern
            (d / "android_boot.img").write_bytes(a_boot)

            # Pure-Python minimal valid LZ4 frame header for deterministic host test
            def fake_lz4(raw: bytes) -> bytes:
                return b"\x04\x22\x4d\x18\x60\x70\x73" + struct.pack("<I", len(raw) | 0x80000000) + raw + b"\x00\x00\x00\x00"

            out_unsigned = d / "unsigned_boot_a.img"
            with patch.object(pack_dualboot, "compress_lz4_frame", side_effect=fake_lz4):
                info = pack_dualboot.pack_dualboot(
                    stub_bytes=bytes(stub),
                    kubuntu_boot=d / "kubuntu_boot.img",
                    android_boot=d / "android_boot.img",
                    out_path=out_unsigned,
                    xml_out=d / "rawprogram4.xml",
                )
            self.assertFalse(info["signed"])
            self.assertTrue((d / "rawprogram4.xml").is_file())

            # Sign synthetically with a real 4096-bit RSA verification math test
            signed_bytes, live_vb, pub_sha1 = make_synthetic_rsa4096_signed_boot(out_unsigned.read_bytes())
            signed_path = d / "signed_boot_a.img"
            vb_path = d / "vbmeta_a.img"
            signed_path.write_bytes(signed_bytes)
            vb_path.write_bytes(live_vb)

            ver = pack_dualboot.verify_avb_rsa4096(
                signed_path,
                vbmeta_path=vb_path,
                expected_pubkey_sha1=pub_sha1,
                expected_rollback=1770249600,
                partition_size=len(signed_bytes),
            )
            self.assertTrue(ver["verified"])
            self.assertTrue(ver["vbmeta_chain_verified"])

            ins = pack_dualboot.inspect_avb(signed_path, vb_path)
            self.assertTrue(ins["vbmeta"]["boot_pubkey_in_vbmeta"])
            self.assertEqual(ins["boot"]["rollback_index"], 1770249600)

            # Tampering 1 byte in payload must fail HashDescriptor digest check
            tampered = bytearray(signed_bytes)
            tampered[4100] ^= 0x01
            (d / "tampered.img").write_bytes(tampered)
            with self.assertRaises(ValueError):
                pack_dualboot.verify_avb_rsa4096(d / "tampered.img", partition_size=len(tampered))

    def test_stage_9008_chunks_and_ascii_guard(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan = {
                "backup_start_4k_lba": 123_365_371,
                "sda17_linux_esp": {"first_4k": 84_043_520, "sectors_4k": 16},
                "sda18_linxroot": {"first_4k": 84_109_056, "bytes": 4 * 1024 * 1024},
            }
            (d / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
            (d / "pri.bin").write_bytes(b"P" * 24576)
            (d / "bak.bin").write_bytes(b"B" * 20480)
            (d / "grub.img").write_bytes(b"G" * (16 * 4096))

            # Synthetic 1.5 MiB ext4 rootfs with 0xEF53 superblock magic
            rootfs = bytearray(1536 * 1024)
            struct.pack_into("<H", rootfs, 0x438, 0xEF53)
            rootfs[0x478:0x480] = b"linxroot"
            (d / "rootfs.img").write_bytes(rootfs)

            # Synthetic 96 MiB boot_a with AVBf footer (created sparsely via seek)
            boot_a = d / "boot_a.img"
            with boot_a.open("wb") as fh:
                fh.truncate(stage_9008.BOOT_PART_BYTES)
                fh.seek(stage_9008.BOOT_PART_BYTES - 64)
                fh.write(b"AVBf")

            stage_dir = d / "ascii_stage"
            # Verify ASCII path guard directly regardless of host TMPDIR encoding
            stage_9008.verify_ascii_path(Path("/tmp/y700_ascii_stage"))
            with self.assertRaises(ValueError):
                stage_9008.verify_ascii_path(d / "中文目录")

            ctx = patch.object(stage_9008, "verify_ascii_path") if not str(d.resolve()).isascii() else patch.object(stage_9008, "verify_ascii_path", wraps=stage_9008.verify_ascii_path)
            with ctx:
                manifest = stage_9008.stage_9008(
                    plan_path=d / "plan.json",
                    gpt_primary=d / "pri.bin",
                    gpt_backup=d / "bak.bin",
                    grub_img=d / "grub.img",
                    rootfs_img=d / "rootfs.img",
                    boot_a_img=boot_a,
                    out_dir=stage_dir,
                    chunk_mib=1,
                )
            self.assertEqual(len(manifest["rootfs_chunks"]), 2)
            self.assertEqual(manifest["rootfs_chunks"][0]["bytes"], 1024 * 1024)
            self.assertEqual(manifest["rootfs_chunks"][1]["bytes"], 512 * 1024)
            self.assertTrue((stage_dir / "rawprogram0_linux_all.xml").is_file())
            self.assertTrue((stage_dir / "readback_verify.xml").is_file())

            # Non-ASCII staging path must always be rejected
            with self.assertRaises(ValueError):
                stage_9008.stage_9008(
                    plan_path=d / "plan.json",
                    gpt_primary=d / "pri.bin",
                    gpt_backup=d / "bak.bin",
                    grub_img=d / "grub.img",
                    rootfs_img=d / "rootfs.img",
                    boot_a_img=boot_a,
                    out_dir=d / "中文目录",
                    chunk_mib=1,
                )


if __name__ == "__main__":
    unittest.main()
