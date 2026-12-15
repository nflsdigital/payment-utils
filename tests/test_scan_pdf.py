"""Reading a boleto from a PDF: typed line in the text, else barcode picture."""

import os
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from payment_utils.main import app
from payment_utils.scan import (
    MultipleBoletos,
    PdfPasswordProtected,
    is_pdf,
    scan_document,
    scan_pdf,
)
from tests.pdf_factory import (
    BANK_44,
    OTHER_BANK_44,
    WATER_44,
    bank_line,
    image_pdf,
    text_pdf,
    utility_line,
)

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "fixtures")
client = TestClient(app)


def as_44(result):
    """Every PDF result is the canonical 44-digit barcode."""
    assert result is not None
    assert len(result.barcode) == 44
    return result.barcode


class TestIsPdf:
    def test_pdf(self):
        assert is_pdf(text_pdf([["x"]]))

    def test_png_is_not(self):
        with open(os.path.join(FIXTURES_DIR, "barcode_bank.png"), "rb") as f:
            assert not is_pdf(f.read())

    def test_empty_is_not(self):
        assert not is_pdf(b"")


class TestTextPdf:
    def test_bank_line_with_dots_and_spaces(self):
        pdf = text_pdf([["Pagador: Fulano", "Vencimento 20/12/2026", bank_line(BANK_44), "Valor 666,53"]])
        assert as_44(scan_pdf(pdf)) == BANK_44

    def test_bank_line_as_one_run_of_digits(self):
        pdf = text_pdf([[bank_line(BANK_44, dotted=False)]])
        assert as_44(scan_pdf(pdf)) == BANK_44

    def test_bank_code_printed_right_before_the_line_does_not_confuse_it(self):
        pdf = text_pdf([["033-7   " + bank_line(BANK_44)]])
        assert as_44(scan_pdf(pdf)) == BANK_44

    def test_utility_line(self):
        pdf = text_pdf([["Conta de agua", utility_line(WATER_44)]])
        assert as_44(scan_pdf(pdf)) == WATER_44

    def test_the_same_boleto_printed_twice_counts_once(self):
        line = bank_line(BANK_44)
        pdf = text_pdf([["Recibo do pagador", line], ["Ficha de compensacao", line]])
        assert as_44(scan_pdf(pdf)) == BANK_44

    def test_boleto_on_a_later_page(self):
        pdf = text_pdf([["Nota fiscal 123"], ["Detalhes"], [bank_line(BANK_44)]])
        assert as_44(scan_pdf(pdf)) == BANK_44

    def test_a_line_with_a_wrong_check_digit_is_not_accepted(self):
        line = bank_line(BANK_44)
        broken = line[:-1] + ("0" if line[-1] != "0" else "1")
        assert scan_pdf(text_pdf([[broken]])) is None

    def test_other_long_numbers_are_ignored(self):
        pdf = text_pdf([["Protocolo 12345678901234567890123456789012345678901234567", "CNPJ 12.345.678/0001-90"]])
        assert scan_pdf(pdf) is None

    def test_two_different_boletos_are_refused(self):
        pdf = text_pdf([[bank_line(BANK_44)], [bank_line(OTHER_BANK_44)]])
        with pytest.raises(MultipleBoletos):
            scan_pdf(pdf)


class TestScannedPdf:
    def test_barcode_picture_with_no_text(self):
        assert as_44(scan_pdf(image_pdf([BANK_44]))) == BANK_44

    def test_two_different_barcode_pictures_are_refused(self):
        with pytest.raises(MultipleBoletos):
            scan_pdf(image_pdf([BANK_44, WATER_44]))

    def test_blank_pdf(self):
        assert scan_pdf(text_pdf([["nada aqui"]])) is None


class TestBadPdf:
    def test_password_protected(self):
        with open(os.path.join(FIXTURES_DIR, "boleto_password.pdf"), "rb") as f:
            with pytest.raises(PdfPasswordProtected):
                scan_pdf(f.read())

    def test_corrupt_pdf_is_just_not_found(self):
        assert scan_pdf(b"%PDF-1.4\nthis is not really a pdf") is None


class TestScanDocument:
    def test_routes_a_pdf(self):
        assert as_44(scan_document(text_pdf([[bank_line(BANK_44)]]))) == BANK_44

    def test_routes_an_image(self):
        with open(os.path.join(FIXTURES_DIR, "barcode_bank.png"), "rb") as f:
            assert scan_document(f.read()) is not None


class TestScanEndpointWithPdf:
    def post(self, data: bytes):
        return client.post("/boleto/scan", files={"image": ("boleto.pdf", BytesIO(data), "application/pdf")})

    def test_pdf_returns_the_same_parsed_data_as_a_photo(self):
        resp = self.post(text_pdf([[bank_line(BANK_44)]]))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["barcode_44"] == BANK_44
        assert body["amount"] == "666.53"
        assert body["type"] == "bank"

    def test_utility_pdf(self):
        resp = self.post(text_pdf([[utility_line(WATER_44)]]))
        assert resp.status_code == 200, resp.text
        assert resp.json()["amount"] == "65.33"

    def test_pdf_without_a_boleto(self):
        resp = self.post(text_pdf([["nada aqui"]]))
        assert resp.status_code == 400
        assert resp.json()["code"] == "NO_BARCODE"

    def test_password_protected_pdf(self):
        with open(os.path.join(FIXTURES_DIR, "boleto_password.pdf"), "rb") as f:
            resp = self.post(f.read())
        assert resp.status_code == 400
        assert resp.json()["code"] == "PDF_PASSWORD"

    def test_pdf_with_two_boletos(self):
        resp = self.post(text_pdf([[bank_line(BANK_44)], [bank_line(OTHER_BANK_44)]]))
        assert resp.status_code == 400
        assert resp.json()["code"] == "MULTIPLE_BOLETOS"

    def test_image_not_found_keeps_its_old_answer(self):
        resp = client.post("/boleto/scan", files={"image": ("bad.jpg", BytesIO(b"not-an-image"), "image/jpeg")})
        assert resp.status_code == 400
        assert resp.json()["detail"] == "No barcode found in image"

    def test_base64_endpoint_accepts_a_pdf_too(self):
        import base64

        encoded = base64.b64encode(text_pdf([[bank_line(BANK_44)]])).decode()
        resp = client.post("/boleto/scan-base64", json={"image_base64": encoded})
        assert resp.status_code == 200, resp.text
        assert resp.json()["barcode_44"] == BANK_44
