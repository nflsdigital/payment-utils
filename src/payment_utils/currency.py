"""Brazilian currency (BRL) parsing, formatting, and normalization utilities."""

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

BARCODE_DIGITS_PATTERN = re.compile(r"\D+")
NUMERIC_INPUT_PATTERN = re.compile(r"[^\d.,]")
DECIMAL_PLACES = Decimal("0.01")


def quantize(amount: Decimal) -> Decimal:
    """Safely round the given Decimal to two places regardless of magnitude."""
    if not amount.is_finite():
        raise ValueError("Amount must be a finite decimal")

    magnitude = format(amount.copy_abs(), "f").replace(".", "")
    digits_needed = len(magnitude) if magnitude else 1

    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, digits_needed + 2)
        return amount.quantize(DECIMAL_PLACES, rounding=ROUND_HALF_UP)


def parse(raw_value: str) -> Decimal:
    """Parse a currency input accepting either ',' or '.' as decimal separator.

    Thousands separators are ignored and the value is quantized to two decimals.
    Raises ValueError for invalid, empty, or non-positive input.
    """
    if raw_value is None:
        raise ValueError("Empty amount")

    stripped = raw_value.strip()
    if not stripped:
        raise ValueError("Empty amount")

    if "-" in stripped or "(" in stripped or ")" in stripped:
        raise ValueError("Amount must be positive")

    if NUMERIC_INPUT_PATTERN.search(stripped):
        raise ValueError("Invalid amount")

    cleaned = stripped
    if not cleaned:
        raise ValueError("Empty amount")

    # Identify the decimal separator (last occurrence of ',' or '.')
    last_comma = cleaned.rfind(",")
    last_dot = cleaned.rfind(".")

    if last_comma == -1 and last_dot == -1:
        integer_part = cleaned
        fractional_part = ""
    else:
        if last_comma > last_dot:
            sep_index = last_comma
        else:
            sep_index = last_dot
        integer_part = cleaned[:sep_index]
        fractional_part = cleaned[sep_index + 1:]

    integer_part = integer_part.replace(".", "").replace(",", "")
    fractional_part = fractional_part.replace(".", "").replace(",", "")

    normalized = integer_part or "0"
    if fractional_part:
        normalized = f"{normalized}.{fractional_part}"

    try:
        amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc

    quantized = quantize(amount)
    if quantized <= 0:
        raise ValueError("Amount must be positive")

    return quantized


def format_brl(amount: Decimal) -> str:
    """Format a Decimal as Brazilian currency string (e.g., R$ 1.234,56)."""
    return f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def normalize_barcode(raw_value: str) -> str:
    """Remove every non-numeric character from a boleto barcode."""
    if not raw_value:
        return ""
    return BARCODE_DIGITS_PATTERN.sub("", raw_value)
