import hashlib
import os
import struct
import tempfile
import unittest
from pathlib import Path

import patch_xt4_212 as P


def build_synthetic_stream(stock: bytes, target: bytes) -> bytes:
    ops = bytearray()
    op_count = 0
    # Copy first 32 bytes, XOR_DIFF middle 32 bytes, Copy remainder
    if len(stock) >= 64:
        ops.append(P.OP_COPY)
        ops.extend(struct.pack("<II", 0, 32))
        op_count += 1

        xored = bytes(a ^ b for a, b in zip(target[32:64], stock[32:64]))
        ops.append(P.OP_XOR_DIFF)
        ops.extend(struct.pack("<I", len(xored)))
        ops.extend(xored)
        op_count += 1

        rem = len(stock) - 64
        if rem > 0:
            ops.append(P.OP_COPY)
            ops.extend(struct.pack("<II", 64, rem))
            op_count += 1
    else:
        xored = bytes(a ^ b for a, b in zip(target, stock))
        ops.append(P.OP_XOR_DIFF)
        ops.extend(struct.pack("<I", len(xored)))
        ops.extend(xored)
        op_count += 1

    header = P.DELTA_HEADER_STRUCT.pack(
        P.DELTA_MAGIC,
        len(stock),
        hashlib.sha256(stock).digest(),
        len(target),
        hashlib.sha256(target).digest(),
        op_count,
    )
    return header + bytes(ops)


class PatcherUnitTests(unittest.TestCase):
    def test_checksum_complement_and_direct(self) -> None:
        sample = bytes(range(16))
        direct = P.checksum(sample, complemented=False)
        comp = P.checksum(sample, complemented=True)
        self.assertEqual(direct, (~sum(sample)) & 0xFFFFFFFF)
        self.assertEqual(comp, (~(len(sample) * 255 - sum(sample))) & 0xFFFFFFFF)

    def test_synthetic_copy_and_xor_roundtrip(self) -> None:
        stock = bytes((i * 17) & 0xFF for i in range(256))
        target = bytearray(stock)
        target[32:64] = bytes((i ^ 0xA5) for i in stock[32:64])
        stream = build_synthetic_stream(stock, bytes(target))
        rebuilt = P.apply_delta_stream(stock, stream)
        self.assertEqual(rebuilt, bytes(target))

    def test_delta_rejects_wrong_source_or_tamper(self) -> None:
        stock = b"A" * 128
        target = b"A" * 32 + b"B" * 32 + b"A" * 64
        stream = build_synthetic_stream(stock, target)

        with self.assertRaises(P.PatchError):
            P.apply_delta_stream(b"C" * 128, stream)

        tampered = bytearray(stream)
        tampered[-1] ^= 0xFF
        with self.assertRaises(P.PatchError):
            P.apply_delta_stream(stock, bytes(tampered))

    def test_rejects_invalid_stock_size_and_digest(self) -> None:
        with self.assertRaises(P.PatchError):
            P.validate_stock_firmware(b"too short")
        with self.assertRaises(P.PatchError):
            P.validate_stock_firmware(b"\x00" * 1024)

    def test_default_patch_file_exists_and_decompresses_header(self) -> None:
        import lzma

        self.assertTrue(P.DEFAULT_PATCH_PATH.is_file())
        with lzma.open(P.DEFAULT_PATCH_PATH, "rb") as f:
            hdr = f.read(P.DELTA_HEADER_STRUCT.size)
        magic, src_len, src_sha, dst_len, dst_sha, op_count = P.DELTA_HEADER_STRUCT.unpack(hdr)
        self.assertEqual(magic, P.DELTA_MAGIC)
        self.assertEqual(src_len, P.STOCK_LEN)
        self.assertEqual(dst_len, P.STOCK_LEN)
        self.assertEqual(src_sha.hex(), P.STOCK_SHA256)
        self.assertEqual(dst_sha.hex(), P.XT4EXIF_SHA256)
        self.assertGreater(op_count, 0)

    @unittest.skipUnless(
        bool(os.environ.get("FWUP0024_DAT")) and Path(os.environ["FWUP0024_DAT"]).is_file(),
        "Set FWUP0024_DAT to local stock X-T4 v2.12 FWUP0024.DAT to run end-to-end build test",
    )
    def test_end_to_end_reproduction_from_stock(self) -> None:
        stock_path = Path(os.environ["FWUP0024_DAT"])
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            results = P.build_variants(
                stock_path=stock_path,
                patch_path=P.DEFAULT_PATCH_PATH,
                output_dir=out_dir,
                variant="both",
                verify_lz=True,
            )
            by_label = {label: (path, sha) for label, path, sha in results}
            self.assertEqual(by_label["xt4exif"][1], P.XT4EXIF_SHA256)
            self.assertEqual(by_label["xm5exif"][1], P.XM5EXIF_SHA256)
            self.assertTrue((out_dir / "SHA256SUMS.txt").is_file())


if __name__ == "__main__":
    unittest.main()
