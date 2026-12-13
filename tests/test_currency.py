from decimal import Decimal

import pytest

from payment_utils.currency import format_brl, normalize_barcode, parse, quantize


class TestParse:
    def test_comma_separator(self):
        assert parse("125,90") == Decimal("125.90")

    def test_dot_separator(self):
        assert parse("125.90") == Decimal("125.90")

    def test_thousands_and_comma(self):
        assert parse("1.234,56") == Decimal("1234.56")

    def test_strips_whitespace(self):
        assert parse(" 2,50 ") == Decimal("2.50")

    def test_integer_input(self):
        assert parse("100") == Decimal("100.00")

    def test_rejects_empty(self):
        with pytest.raises(ValueError):
            parse("")

    def test_rejects_none(self):
        with pytest.raises(ValueError):
            parse(None)

    def test_rejects_negative(self):
        with pytest.raises(ValueError):
            parse("-1")

    def test_rejects_letters(self):
        with pytest.raises(ValueError):
            parse("abc")

    def test_rejects_zero(self):
        with pytest.raises(ValueError):
            parse("0")


class TestQuantize:
    def test_rounds_to_two_places(self):
        assert quantize(Decimal("1.005")) == Decimal("1.01")

    def test_large_number(self):
        result = quantize(Decimal("9" * 35))
        assert str(result).endswith(".00")

    def test_rejects_infinity(self):
        with pytest.raises(ValueError):
            quantize(Decimal("Infinity"))


class TestFormatBrl:
    def test_simple(self):
        assert format_brl(Decimal("125.90")) == "R$ 125,90"

    def test_thousands(self):
        assert format_brl(Decimal("1234.56")) == "R$ 1.234,56"

    def test_large(self):
        assert format_brl(Decimal("1000000.00")) == "R$ 1.000.000,00"

    def test_small(self):
        assert format_brl(Decimal("0.50")) == "R$ 0,50"


class TestNormalizeBarcode:
    def test_strips_non_digits(self):
        assert normalize_barcode("8367 8000 1200-3456") == "8367800012003456"
        assert normalize_barcode("8367.8000.1200.3456") == "8367800012003456"

    def test_digits_only_unchanged(self):
        assert normalize_barcode("12345") == "12345"

    def test_empty(self):
        assert normalize_barcode("") == ""
