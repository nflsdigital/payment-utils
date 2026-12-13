"""Tests for the barcode image scanning module."""

import os

import pytest

from payment_utils.scan import scan_barcode, ScanResult

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


class TestScanBarcode:
    def test_decodes_barcode_from_image(self):
        image_path = os.path.join(FIXTURES_DIR, "barcode_bank.png")
        with open(image_path, "rb") as f:
            result = scan_barcode(f.read())
        assert result is not None
        assert len(result.barcode) in (44, 47, 48)
        assert result.barcode.isdigit()

    def test_decodes_rotated_barcode(self):
        image_path = os.path.join(FIXTURES_DIR, "barcode_rotated.png")
        with open(image_path, "rb") as f:
            result = scan_barcode(f.read())
        assert result is not None
        assert len(result.barcode) in (44, 47, 48)

    def test_returns_none_for_no_barcode(self):
        # 1x1 white pixel PNG
        import struct
        import zlib

        def _make_white_png() -> bytes:
            raw = b"\x00\xff\xff\xff"
            compressed = zlib.compress(raw)
            chunks = b""
            for ctype, data in [
                (b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)),
                (b"IDAT", compressed),
                (b"IEND", b""),
            ]:
                chunk = ctype + data
                crc = struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
                chunks += struct.pack(">I", len(data)) + chunk + crc
            return b"\x89PNG\r\n\x1a\n" + chunks

        result = scan_barcode(_make_white_png())
        assert result is None

    def test_returns_none_for_invalid_image(self):
        result = scan_barcode(b"not an image")
        assert result is None

    def test_returns_none_for_empty_bytes(self):
        result = scan_barcode(b"")
        assert result is None
