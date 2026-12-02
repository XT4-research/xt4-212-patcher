#!/usr/bin/env python3
"""Offline incremental delta patcher for FUJIFILM X-T4 v2.12 firmware.

Applies a compact LZMA-compressed COPY/XOR_DIFF delta to a user-supplied,
unmodified stock X-T4 v2.12 FWUP0024.DAT to deterministically reconstruct
both 2026-12-01 NN/REALA ACE Full ISP + 2-hour recording variants:
  - xt4exif (original X-T4 EXIF model string)
  - xm5exif (X-M5 EXIF model string)

Contains no vendor firmware images. Uses Python 3.10+ standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import lzma
import struct
import sys
from pathlib import Path

STOCK_LEN = 51_278_280
STOCK_SHA256 = "853d273b5603d3a2b93493f0ebd6a762b0b4b6bdc70317777775ae5f8ed93bc5"
XT4EXIF_SHA256 = "fa8bc4f1ccddc972529a6469bdb14b558b37cbd3a7dc0681145a5b03a6fa26a0"
XM5EXIF_SHA256 = "9963a7936bb67cc5990cc1bd2d1b84c4d99e3d16115539d4b614e0b56130683c"

KNOWN_VARIANTS = {
    STOCK_SHA256: "Stock FUJIFILM X-T4 v2.12 (FWUP0024.DAT)",
    XT4EXIF_SHA256: "X-T4 v2.12 NN/REALA ACE Full ISP + 2h Rec (X-T4 EXIF)",
    XM5EXIF_SHA256: "X-T4 v2.12 NN/REALA ACE Full ISP + 2h Rec (X-M5 EXIF)",
}

NATIVE = 0x274
COMPLEMENT = bytes(255 - x for x in range(256))
SLOTS = {
    5: {"flash": 0x260000, "capacity": 0x360000, "descriptor": 0x14038C},
    6: {"flash": 0x5C0000, "capacity": 0x520000, "descriptor": 0x1403B0},
    7: {"flash": 0xAE0000, "capacity": 0x480000, "descriptor": 0x1403D4},
    1: {"flash": 0x1A00000, "capacity": 0x340000, "descriptor": 0x1402D8},
}
RANGES = [
    ("main", 0x244, 0x20C, True),
    ("secondary1", 0x24C, 0x210, True),
    ("secondary2", 0x254, 0x214, True),
    ("restore1", 0x25C, 0x264, False),
    ("restore2", 0x268, 0x270, False),
    ("additional1", 0x220, 0x21C, True),
    ("additional2", 0x22C, 0x228, True),
]

DELTA_MAGIC = b"XT4P1201"
DELTA_HEADER_STRUCT = struct.Struct("<8sI32sI32sI")
OP_COPY = 0x01
OP_XOR_DIFF = 0x02

MODEL_EXIF_OFFSET = 0xC03D2
MODEL_XT4_COMP = bytes([0xAB, 0xCB])  # ~b"T4"
MODEL_XM5_COMP = bytes([0xB2, 0xCA])  # ~b"M5"

DEFAULT_PATCH_PATH = Path(__file__).resolve().parent / "patches" / "xt4_212_1201.patch.xz"


class PatchError(RuntimeError):
    """Raised on invalid firmware input, corrupt patch, or verification failure."""


def sha256_hex(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def checksum(data: bytes | bytearray, complemented: bool) -> int:
    total = sum(data)
    if complemented:
        total = len(data) * 255 - total
    return (~total) & 0xFFFFFFFF


def range_records(container: bytes | bytearray) -> list[dict]:
    records = []
    for name, pair_at, check_at, complemented in RANGES:
        offset, size = struct.unpack_from("<2I", container, pair_at)
        if offset == 0xFFFFFFFF or size == 0:
            raise PatchError(f"{name}: unexpected disabled range")
        start = NATIVE + offset
        stop = start + size
        if not (NATIVE <= start < stop <= len(container)):
            raise PatchError(f"{name}: range outside container")
        recorded = struct.unpack_from("<I", container, check_at)[0]
        calculated = checksum(container[start:stop], complemented)
        records.append(
            {
                "name": name,
                "start": start,
                "end": stop,
                "checksum_field": check_at,
                "recorded": recorded,
                "calculated": calculated,
                "matches": recorded == calculated,
                "complemented": complemented,
            }
        )
    ordered = sorted(records, key=lambda r: r["start"])
    if ordered[0]["start"] != NATIVE or ordered[-1]["end"] != len(container):
        raise PatchError("declared ranges do not cover container payload")
    if not all(a["end"] == b["start"] for a, b in zip(ordered, ordered[1:])):
        raise PatchError("declared ranges overlap or contain gaps")
    return records


def recompute_checksums(container: bytearray) -> None:
    for entry in range_records(container):
        val = checksum(container[entry["start"] : entry["end"]], entry["complemented"])
        struct.pack_into("<I", container, entry["checksum_field"], val)


def decode_record(record: bytes) -> tuple[bytes, dict]:
    if len(record) < 20:
        raise PatchError("LZ record header truncated")
    size, total, pages, chunk, method = struct.unpack_from("<5I", record)
    if size == 0 or total != len(record):
        raise PatchError("LZ record length mismatch")
    if chunk != 0x4000 or method != 4:
        raise PatchError("unsupported LZ chunk/method")
    if pages != (total + chunk - 1) // chunk:
        raise PatchError("LZ page count mismatch")
    if total % chunk == 0:
        raise PatchError("unexpected exact full final feed")

    out = bytearray()
    at = 20
    boundary_ends = 0
    tokens = 0
    while at < total:
        begin = at
        if chunk - (at % chunk) == 1:
            raise PatchError("LZ token begins in final page byte")
        token = record[at]
        at += 1
        if 0 < token < 128:
            end = at + token
            if end > total:
                raise PatchError("truncated LZ literal")
            if begin // chunk != (end - 1) // chunk:
                raise PatchError("LZ literal crosses page boundary")
            out.extend(record[at:end])
            at = end
        elif token >= 128:
            if at >= total:
                raise PatchError("truncated LZ match")
            second = record[at]
            at += 1
            if begin // chunk != (at - 1) // chunk:
                raise PatchError("LZ match crosses page boundary")
            distance = ((token & 127) << 4) | (second >> 4)
            length = second & 15
            if not (3 <= distance <= 2047 and 1 <= length <= min(15, distance)):
                raise PatchError("LZ match outside observed domain")
            if distance > len(out):
                raise PatchError("LZ match before decoded start")
            if not (length >= 3 or begin % chunk == 0 or at % chunk == 0):
                raise PatchError("short LZ match away from feed boundary")
            source = len(out) - distance
            out.extend(out[source : source + length])
        else:
            raise PatchError("zero LZ control token")
        if len(out) > size:
            raise PatchError("decoded output exceeds header size")
        if at % chunk == 0:
            boundary_ends += 1
        tokens += 1

    if len(out) != size:
        raise PatchError("decoded output length mismatch")
    if boundary_ends != pages - 1:
        raise PatchError("missing LZ token end at feed boundary")
    return bytes(out), {"decoded_bytes": size, "record_bytes": total, "pages": pages, "tokens": tokens}


def validate_container(data: bytes | bytearray, verify_lz: bool = True) -> dict:
    if len(data) != STOCK_LEN:
        raise PatchError(f"invalid firmware size {len(data)} (expected {STOCK_LEN} bytes)")
    hdr_magic = struct.unpack_from("<I", data, 0)[0]
    ver_major, ver_minor = struct.unpack_from("<2I", data, 0x204)
    if hdr_magic != 6 or (ver_major, ver_minor) != (2, 0x12):
        raise PatchError(f"unsupported firmware header (magic={hdr_magic}, version={ver_major}.{ver_minor:02x})")

    ranges = range_records(data)
    bad_ranges = [r["name"] for r in ranges if not r["matches"]]
    if bad_ranges:
        raise PatchError(f"container checksum mismatch in ranges: {', '.join(bad_ranges)}")

    slot_stats = {}
    if verify_lz:
        view = bytes(data).translate(COMPLEMENT)
        for slot, cfg in SLOTS.items():
            fields = struct.unpack_from("<9I", view, cfg["descriptor"])
            if fields[0] != slot or fields[5] != cfg["flash"] or fields[6] != cfg["capacity"]:
                raise PatchError(f"slot {slot}: descriptor mismatch")
            start = NATIVE + cfg["flash"]
            capacity = cfg["capacity"]
            header = bytes(data[start : start + 20]).translate(COMPLEMENT)
            total = struct.unpack_from("<I", header, 4)[0]
            if not (20 < total <= capacity):
                raise PatchError(f"slot {slot}: record length {total} exceeds capacity {capacity}")
            record = bytes(data[start : start + total]).translate(COMPLEMENT)
            _, stats = decode_record(record)
            slot_stats[slot] = stats

    digest = sha256_hex(data)
    return {
        "sha256": digest,
        "size": len(data),
        "known_identity": KNOWN_VARIANTS.get(digest, "Unrecognized custom/modified container"),
        "ranges_ok": True,
        "slots": slot_stats,
    }


def validate_stock_firmware(stock: bytes) -> None:
    if len(stock) != STOCK_LEN:
        raise PatchError(
            f"Stock firmware size mismatch: {len(stock)} bytes (expected {STOCK_LEN} bytes for X-T4 v2.12 FWUP0024.DAT)."
        )
    digest = sha256_hex(stock)
    if digest != STOCK_SHA256:
        raise PatchError(
            f"Stock firmware SHA-256 mismatch:\n  actual:   {digest}\n  expected: {STOCK_SHA256}\n"
            "Please provide an unmodified official FUJIFILM X-T4 v2.12 FWUP0024.DAT."
        )
    validate_container(stock, verify_lz=False)


def apply_delta_stream(stock: bytes, stream: bytes) -> bytes:
    if len(stream) < DELTA_HEADER_STRUCT.size:
        raise PatchError("delta stream truncated")
    magic, src_len, src_sha, dst_len, dst_sha, op_count = DELTA_HEADER_STRUCT.unpack_from(stream, 0)
    if magic != DELTA_MAGIC:
        raise PatchError("invalid delta magic header")
    if len(stock) != src_len or hashlib.sha256(stock).digest() != src_sha:
        raise PatchError("stock firmware does not match delta source digest")

    out = bytearray()
    at = DELTA_HEADER_STRUCT.size
    for _ in range(op_count):
        if at >= len(stream):
            raise PatchError("unexpected EOF in delta op stream")
        op = stream[at]
        at += 1
        if op == OP_COPY:
            if at + 8 > len(stream):
                raise PatchError("truncated COPY op")
            src_off, length = struct.unpack_from("<II", stream, at)
            at += 8
            if src_off + length > src_len:
                raise PatchError("COPY op out of source bounds")
            out.extend(stock[src_off : src_off + length])
        elif op == OP_XOR_DIFF:
            if at + 4 > len(stream):
                raise PatchError("truncated XOR_DIFF op")
            (length,) = struct.unpack_from("<I", stream, at)
            at += 4
            if at + length > len(stream):
                raise PatchError("truncated XOR_DIFF payload")
            pos = len(out)
            if pos + length > src_len:
                raise PatchError("XOR_DIFF op out of source bounds")
            diff_slice = stream[at : at + length]
            src_slice = stock[pos : pos + length]
            out.extend(bytes(d ^ s for d, s in zip(diff_slice, src_slice)))
            at += length
        else:
            raise PatchError(f"unknown delta opcode: {op:#x}")

    if at != len(stream):
        raise PatchError("trailing bytes after delta op stream")
    if len(out) != dst_len:
        raise PatchError(f"reconstructed size mismatch: {len(out)} != {dst_len}")
    result = bytes(out)
    if hashlib.sha256(result).digest() != dst_sha:
        raise PatchError("reconstructed firmware digest mismatch")
    return result


def make_xm5exif_variant(xt4exif_bytes: bytes) -> bytes:
    out = bytearray(xt4exif_bytes)
    if out[MODEL_EXIF_OFFSET : MODEL_EXIF_OFFSET + 2] != MODEL_XT4_COMP:
        raise PatchError("unexpected EXIF model bytes at 0xc03d2")
    out[MODEL_EXIF_OFFSET : MODEL_EXIF_OFFSET + 2] = MODEL_XM5_COMP
    recompute_checksums(out)
    return bytes(out)


def build_variants(
    stock_path: Path,
    patch_path: Path,
    output_dir: Path,
    variant: str = "both",
    verify_lz: bool = True,
) -> list[tuple[str, Path, str]]:
    stock = stock_path.read_bytes()
    validate_stock_firmware(stock)

    stream = lzma.decompress(patch_path.read_bytes())
    xt4exif_data = apply_delta_stream(stock, stream)

    targets: list[tuple[str, str, bytes, str]] = []
    if variant in ("both", "xt4exif"):
        targets.append(("xt4exif", "FWUP0024_xt4exif.DAT", xt4exif_data, XT4EXIF_SHA256))
    if variant in ("both", "xm5exif"):
        xm5exif_data = make_xm5exif_variant(xt4exif_data)
        targets.append(("xm5exif", "FWUP0024_xm5exif.DAT", xm5exif_data, XM5EXIF_SHA256))

    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, Path, str]] = []
    sha_lines: list[str] = []

    for label, filename, payload, expected_sha in targets:
        info = validate_container(payload, verify_lz=verify_lz)
        if info["sha256"] != expected_sha:
            raise PatchError(f"{label} output SHA-256 mismatch: {info['sha256']} != {expected_sha}")
        out_file = output_dir / filename
        out_file.write_bytes(payload)
        results.append((label, out_file, info["sha256"]))
        sha_lines.append(f"{info['sha256']}  {filename}")

    (output_dir / "SHA256SUMS.txt").write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    return results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build latest X-T4 v2.12 NN/REALA ACE + 2h Rec firmware variants from stock FWUP0024.DAT."
    )
    parser.add_argument(
        "stock_dat",
        nargs="?",
        type=Path,
        help="Path to unmodified stock FUJIFILM X-T4 v2.12 FWUP0024.DAT",
    )
    parser.add_argument(
        "-p",
        "--patch",
        type=Path,
        default=DEFAULT_PATCH_PATH,
        help=f"Path to delta patch file (default: {DEFAULT_PATCH_PATH.name})",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory for generated .DAT files (default: ./output)",
    )
    parser.add_argument(
        "--variant",
        choices=("both", "xt4exif", "xm5exif"),
        default="both",
        help="Which variant(s) to generate (default: both)",
    )
    parser.add_argument(
        "--skip-lz-verify",
        action="store_true",
        help="Skip full LZ slot stream decoding self-check (SHA-256 and checksums are still verified)",
    )
    parser.add_argument(
        "--verify",
        type=Path,
        metavar="DAT_PATH",
        help="Verify checksums, LZ slots, and SHA-256 identity of an existing .DAT file and exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.verify is not None:
            data = args.verify.read_bytes()
            info = validate_container(data, verify_lz=not args.skip_lz_verify)
            print(f"File:     {args.verify}")
            print(f"Size:     {info['size']} bytes")
            print(f"SHA-256:  {info['sha256']}")
            print(f"Identity: {info['known_identity']}")
            print("Ranges:   All 7 container checksums PASSED")
            if info["slots"]:
                print("LZ Slots: Slots 1, 5, 6, 7 decoded & page-boundary verified PASSED")
            return 0

        if args.stock_dat is None:
            raise PatchError("Please provide the path to stock X-T4 v2.12 FWUP0024.DAT, or use --verify.")
        if not args.stock_dat.is_file():
            raise PatchError(f"Stock firmware file not found: {args.stock_dat}")
        if not args.patch.is_file():
            raise PatchError(f"Delta patch file not found: {args.patch}")

        results = build_variants(
            stock_path=args.stock_dat,
            patch_path=args.patch,
            output_dir=args.output_dir,
            variant=args.variant,
            verify_lz=not args.skip_lz_verify,
        )
        print("Successfully built and verified:")
        for label, path, digest in results:
            print(f"  [{label}] {path}  (SHA-256: {digest})")
        print(f"  [sha256]  {args.output_dir / 'SHA256SUMS.txt'}")
        print("Note: Rename the chosen output file to FWUP0024.DAT before copying to your SD card root.")
        return 0
    except PatchError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
