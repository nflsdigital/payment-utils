"""Integration tests for the FastAPI endpoints."""

import os
from io import BytesIO

from fastapi.testclient import TestClient

from payment_utils.main import app

client = TestClient(app)

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


class TestBoletoParseEndpoint:
    def test_parse_bank_boleto(self):
        barcode = "2379" + "1" + "1400" + "0000012345" + "3" * 25
        resp = client.post("/boleto/parse", json={"barcode": barcode})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "bank"
        assert data["bank_code"] == "237"
        assert data["amount"] == "123.45"
        assert data["due_date"] == "2026-03-29"

    def test_parse_convenio_44(self):
        resp = client.post("/boleto/parse", json={"barcode": "85830000003566203852607907162607541429767330"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "convenio"
        assert data["amount"] == "356.62"
        assert data["due_date"] is None

    def test_parse_convenio_48(self):
        resp = client.post("/boleto/parse", json={"barcode": "8" * 48})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "convenio"
        assert data["due_date"] is None

    def test_parse_normalizes_input(self):
        barcode = "2379" + "1" + "1400" + "0000012345" + "3" * 25
        formatted = " ".join([barcode[i:i+4] for i in range(0, len(barcode), 4)])
        resp = client.post("/boleto/parse", json={"barcode": formatted})
        assert resp.status_code == 200
        assert resp.json()["type"] == "bank"

    def test_parse_invalid_length(self):
        resp = client.post("/boleto/parse", json={"barcode": "12345"})
        assert resp.status_code == 400

    def test_parse_empty(self):
        resp = client.post("/boleto/parse", json={"barcode": ""})
        assert resp.status_code == 400


class TestBoletoValidateEndpoint:
    def test_validate_valid_barcode(self):
        barcode = "2379" + "1" + "1400" + "0000012345" + "3" * 25
        resp = client.post("/boleto/validate", json={"barcode": barcode})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "bank"
        assert data["length"] == 44

    def test_validate_invalid_length(self):
        resp = client.post("/boleto/validate", json={"barcode": "12345"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert data["type"] == "unknown"


class TestCurrencyParseEndpoint:
    def test_parse_comma(self):
        resp = client.post("/currency/parse", json={"value": "125,90"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["amount"] == "125.90"
        assert data["formatted"] == "R$ 125,90"

    def test_parse_invalid(self):
        resp = client.post("/currency/parse", json={"value": "abc"})
        assert resp.status_code == 400


class TestCurrencyFormatEndpoint:
    def test_format(self):
        resp = client.post("/currency/format", json={"amount": "1234.56"})
        assert resp.status_code == 200
        assert resp.json()["formatted"] == "R$ 1.234,56"

    def test_format_invalid(self):
        resp = client.post("/currency/format", json={"amount": "not-a-number"})
        assert resp.status_code == 400


class TestPixValidateKeyEndpoint:
    def test_valid_cpf(self):
        resp = client.post("/pix/validate-key", json={"key": "529.982.247-25"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["type"] == "cpf"

    def test_valid_email(self):
        resp = client.post("/pix/validate-key", json={"key": "user@example.com"})
        assert resp.status_code == 200
        assert resp.json()["type"] == "email"

    def test_invalid(self):
        resp = client.post("/pix/validate-key", json={"key": "not-valid"})
        assert resp.status_code == 200
        assert resp.json()["valid"] is False


class TestHealth:
    def test_health(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"


class TestBoletoScanEndpoint:
    def test_scan_valid_barcode_image(self):
        image_path = os.path.join(FIXTURES_DIR, "barcode_bank.png")
        with open(image_path, "rb") as f:
            resp = client.post("/boleto/scan", files={"image": ("barcode.png", f, "image/png")})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "bank"
        assert data["bank_code"] == "237"
        assert data["amount"] is not None

    def test_scan_rotated_image(self):
        image_path = os.path.join(FIXTURES_DIR, "barcode_rotated.png")
        with open(image_path, "rb") as f:
            resp = client.post("/boleto/scan", files={"image": ("barcode.png", f, "image/png")})
        assert resp.status_code == 200
        assert resp.json()["type"] == "bank"

    def test_scan_no_barcode_found(self):
        import struct
        import zlib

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
        white_png = b"\x89PNG\r\n\x1a\n" + chunks

        resp = client.post("/boleto/scan", files={"image": ("white.png", BytesIO(white_png), "image/png")})
        assert resp.status_code == 400
        assert "no barcode" in resp.json()["detail"].lower()

    def test_scan_invalid_image(self):
        resp = client.post("/boleto/scan", files={"image": ("bad.jpg", BytesIO(b"not-an-image"), "image/jpeg")})
        assert resp.status_code == 400


class TestBoletoScanBase64Endpoint:
    def test_scan_base64_valid_image(self):
        import base64

        image_path = os.path.join(FIXTURES_DIR, "barcode_bank.png")
        with open(image_path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode()
        resp = client.post("/boleto/scan-base64", json={"image_base64": encoded})
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "bank"
        assert data["bank_code"] == "237"
        assert data["amount"] is not None

    def test_scan_base64_invalid_encoding(self):
        resp = client.post("/boleto/scan-base64", json={"image_base64": "not-valid-base64!!!"})
        assert resp.status_code == 400
        assert "base64" in resp.json()["detail"].lower()

    def test_scan_base64_no_barcode(self):
        import base64

        # 1x1 white pixel PNG
        import struct
        import zlib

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
        white_png = b"\x89PNG\r\n\x1a\n" + chunks

        encoded = base64.b64encode(white_png).decode()
        resp = client.post("/boleto/scan-base64", json={"image_base64": encoded})
        assert resp.status_code == 400
        assert "no barcode" in resp.json()["detail"].lower()
