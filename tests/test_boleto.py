from datetime import date
from decimal import Decimal

from payment_utils.boleto import (
    extract_amount,
    extract_due_date,
    identify,
    linha_digitavel_to_barcode,
    validate_check_digit,
)


class TestLinhaDigitavelToBarcode:
    def test_converts_47_to_44(self):
        ld = "23793333303333333333033333333330199620000012345"
        assert len(ld) == 47
        result = linha_digitavel_to_barcode(ld)
        assert len(result) == 44

    def test_44_digit_passthrough(self):
        barcode = "23791996200000123453333333333333333333333333"
        assert linha_digitavel_to_barcode(barcode) == barcode

    def test_44_digit_convenio_passthrough(self):
        barcode = "85830000003566203852607907162607541429767330"
        assert linha_digitavel_to_barcode(barcode) == barcode

    def test_48_digit_returns_none(self):
        assert linha_digitavel_to_barcode("8" * 48) is None

    def test_invalid_length_returns_none(self):
        assert linha_digitavel_to_barcode("12345") is None
        assert linha_digitavel_to_barcode("") is None


class TestExtractDueDate:
    def test_old_cycle_factor(self):
        barcode = "23791996200000123453333333333333333333333333"
        assert extract_due_date(barcode) == date(2025, 1, 15)

    def test_factor_zero_returns_none(self):
        barcode = "23791000000000123453333333333333333333333333"
        assert extract_due_date(barcode) is None

    def test_new_cycle_factor_1000(self):
        barcode = "2379" + "1" + "1000" + "0000012345" + "3" * 25
        assert extract_due_date(barcode) == date(2025, 2, 22)

    def test_new_cycle_factor_1400(self):
        barcode = "2379" + "1" + "1400" + "0000012345" + "3" * 25
        assert extract_due_date(barcode) == date(2026, 3, 29)

    def test_high_factor_stays_old_cycle(self):
        # Factor 9900: old=2024-11-14 (~510d away), new=2049-07-06 (~8491d away)
        # Valid until ~2037 when midpoint shifts
        barcode = "2379" + "1" + "9900" + "0000012345" + "3" * 25
        assert extract_due_date(barcode) == date(2024, 11, 14)

    def test_48_digit_convenio_returns_none(self):
        assert extract_due_date("8" * 48) is None

    def test_44_digit_convenio_returns_none(self):
        # Real convenio barcode (starts with 8, 44 digits) — no date field
        barcode = "85830000003566203852607907162607541429767330"
        assert extract_due_date(barcode) is None


class TestExtractAmount:
    def test_extracts_bank_boleto_amount(self):
        barcode = "23791996200000123453333333333333333333333333"
        assert extract_amount(barcode) == Decimal("123.45")

    def test_zero_amount_returns_none(self):
        barcode = "23791996200000000003333333333333333333333333"
        assert extract_amount(barcode) is None

    def test_small_amount(self):
        barcode = "2379" + "1" + "8434" + "0000000100" + "3" * 25
        assert extract_amount(barcode) == Decimal("1.00")

    def test_large_amount(self):
        barcode = "2379" + "1" + "8434" + "9999999999" + "3" * 25
        assert extract_amount(barcode) == Decimal("99999999.99")

    def test_convenio_44_extracts_amount(self):
        # Real convenio: amount at positions [4:15] = 00000035662 = R$ 356.62
        barcode = "85830000003566203852607907162607541429767330"
        assert extract_amount(barcode) == Decimal("356.62")

    def test_convenio_44_zero_amount(self):
        barcode = "8583" + "0" * 11 + "0" * 29
        assert extract_amount(barcode) is None

    def test_48_digit_convenio_returns_none(self):
        # 48-digit LD not converted, so returns None
        assert extract_amount("8" * 48) is None


class TestIdentify:
    def test_bank_boleto(self):
        barcode = "23791996200000123453333333333333333333333333"
        info = identify(barcode)
        assert info["type"] == "bank"
        assert info["bank_code"] == "237"
        assert info["bank_name"] == "Bradesco"
        assert info["has_amount"] is True
        assert info["has_due_date"] is True

    def test_convenio_44_digit(self):
        barcode = "85830000003566203852607907162607541429767330"
        info = identify(barcode)
        assert info["type"] == "convenio"
        assert info["bank_code"] is None
        assert info["segment"] == "Órgãos governamentais"
        assert info["has_amount"] is True
        assert info["has_due_date"] is False

    def test_convenio_48_digit(self):
        info = identify("8" * 48)
        assert info["type"] == "convenio"
        assert info["bank_code"] is None

    def test_invalid_length(self):
        info = identify("12345")
        assert info["type"] == "unknown"

    def test_bank_no_amount(self):
        barcode = "2379" + "1" + "1400" + "0000000000" + "3" * 25
        info = identify(barcode)
        assert info["has_amount"] is False
        assert info["has_due_date"] is True


class TestValidateCheckDigit:
    def test_convenio_44_returns_none(self):
        barcode = "85830000003566203852607907162607541429767330"
        assert validate_check_digit(barcode) is None

    def test_convenio_48_returns_none(self):
        assert validate_check_digit("8" * 48) is None

    def test_invalid_length_returns_none(self):
        assert validate_check_digit("12345") is None
