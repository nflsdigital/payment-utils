"""Boleto (bank slip) barcode parsing utilities.

Two types of boletos exist in Brazil:

BANK BOLETOS (títulos bancários) — first digit is NOT 8:
  44-digit barcode layout (0-indexed):
    [0:3]   Bank code
    [3]     Currency (9 = BRL)
    [4]     Check digit (mod 11)
    [5:9]   Due date factor (fator de vencimento)
    [9:19]  Amount in centavos, zero-padded
    [19:44] Free field (bank-specific)
  47-digit linha digitável is the human-typed form with inserted check digits
  at positions 9, 20, 31.

CONVENIO BOLETOS (arrecadação) — first digit IS 8:
  44-digit barcode layout (0-indexed):
    [0]     Product ID (always 8)
    [1]     Segment (1-9)
    [2]     Value type (6/7 = reference, 8/9 = effective)
    [3]     Check digit
    [4:15]  Amount in centavos (11 digits)
    [15:44] Free field (company-specific, no standard date field)
  48-digit linha digitável is the human-typed form with inserted check digits.

NOTE: All functions assume the input barcode/LD string contains only digits.
Callers must normalize input first (e.g., via currency.normalize_barcode).
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

# FEBRABAN base date for the due date factor (original cycle)
_BASE_DATE = date(1997, 10, 7)
# New cycle start: factor 1000 resets to this date (2025-02-22)
_NEW_CYCLE_DATE = date(2025, 2, 22)

# Known bank codes (3-digit) — most common Brazilian banks
_BANK_NAMES = {
    "001": "Banco do Brasil",
    "033": "Santander",
    "041": "Banrisul",
    "077": "Inter",
    "104": "Caixa Econômica Federal",
    "237": "Bradesco",
    "260": "Nubank",
    "341": "Itaú",
    "399": "HSBC",
    "422": "Safra",
    "745": "Citibank",
    "756": "Sicoob",
}

# Convenio segment names
_SEGMENT_NAMES = {
    "1": "Prefeituras",
    "2": "Saneamento",
    "3": "Energia/Gás",
    "4": "Telecomunicações",
    "5": "Órgãos governamentais",
    "6": "Diversos",
    "7": "Multas de trânsito",
    "8": "Exclusivo bancário",
    "9": "Exclusivo bancário",
}


def _is_convenio(code: str) -> bool:
    """Check if a barcode is a convenio (arrecadação) boleto.

    Convenio boletos start with digit 8 and are either 44 or 48 digits.
    """
    return len(code) in (44, 48) and code[0] == "8"


def linha_digitavel_to_barcode(code: str) -> Optional[str]:
    """Convert a 47-digit linha digitável to the canonical 44-digit barcode.

    Returns the input unchanged if already 44 digits (bank or convenio).
    Returns None for 48-digit convenio linha digitável or invalid lengths.

    Only applies to bank boletos (47→44). Convenio boletos use a different
    linha digitável format (48 digits) which is not converted here.
    """
    if len(code) == 44:
        return code
    if len(code) != 47:
        return None

    ld = code
    barcode = (
        ld[0:4]       # bank code + currency
        + ld[32]      # main check digit
        + ld[33:37]   # due date factor
        + ld[37:47]   # amount
        + ld[4:9]     # free field part 1 (field 1, skip check at pos 9)
        + ld[10:20]   # free field part 2 (field 2, skip check at pos 20)
        + ld[21:31]   # free field part 3 (field 3, skip check at pos 31)
    )
    return barcode


def extract_due_date(code: str) -> Optional[date]:
    """Extract the due date from a boleto barcode or linha digitável.

    Returns None if the code is a convenio (no standard date field),
    invalid, or has factor 0000 (no due date encoded).

    Disambiguation between old cycle (2000-2025) and new cycle (2025-2049):
    both cycles use factors 1000-9999. We compute both candidate dates and
    pick whichever is closest to today.
    """
    barcode = linha_digitavel_to_barcode(code)
    if barcode is None:
        return None

    # Convenio boletos (first digit 8) have no standard date field
    if _is_convenio(barcode):
        return None

    factor_str = barcode[5:9]
    factor = int(factor_str)
    if factor == 0:
        return None

    old_candidate = _BASE_DATE + timedelta(days=factor)
    new_candidate = _NEW_CYCLE_DATE + timedelta(days=factor - 1000)

    today = date.today()
    if abs((today - old_candidate).days) <= abs((today - new_candidate).days):
        return old_candidate
    return new_candidate


def extract_amount(code: str) -> Optional[Decimal]:
    """Extract the payment amount from a boleto barcode or linha digitável.

    Handles both bank boletos (amount at positions [9:19], 10 digits) and
    convenio boletos (amount at positions [4:15], 11 digits).

    Returns None if invalid or amount is zero (variable amount).
    """
    barcode = linha_digitavel_to_barcode(code)
    if barcode is None:
        return None

    if _is_convenio(barcode):
        # Convenio: 11-digit amount at positions [4:15]
        amount_str = barcode[4:15]
    else:
        # Bank boleto: 10-digit amount at positions [9:19]
        amount_str = barcode[9:19]

    amount_centavos = int(amount_str)
    if amount_centavos == 0:
        return None

    return Decimal(amount_centavos) / Decimal(100)


def identify(code: str) -> dict:
    """Return metadata about a boleto barcode or linha digitável.

    Returns a dict with: type, bank_code, bank_name, segment, has_amount, has_due_date.
    """
    barcode = linha_digitavel_to_barcode(code)
    if barcode is None:
        # Could be a 48-digit convenio linha digitável
        if len(code) == 48 and code[0] == "8":
            return {
                "type": "convenio",
                "bank_code": None,
                "bank_name": None,
                "segment": _SEGMENT_NAMES.get(code[1]),
                "has_amount": True,  # 48-digit LD also encodes amount
                "has_due_date": False,
            }
        return {
            "type": "unknown",
            "bank_code": None,
            "bank_name": None,
            "segment": None,
            "has_amount": False,
            "has_due_date": False,
        }

    if _is_convenio(barcode):
        amount_centavos = int(barcode[4:15])
        return {
            "type": "convenio",
            "bank_code": None,
            "bank_name": None,
            "segment": _SEGMENT_NAMES.get(barcode[1]),
            "has_amount": amount_centavos > 0,
            "has_due_date": False,
        }

    bank_code = barcode[0:3]
    factor = int(barcode[5:9])
    amount_centavos = int(barcode[9:19])

    return {
        "type": "bank",
        "bank_code": bank_code,
        "bank_name": _BANK_NAMES.get(bank_code),
        "segment": None,
        "has_amount": amount_centavos > 0,
        "has_due_date": factor > 0,
    }


def validate_check_digit(code: str) -> Optional[bool]:
    """Validate the check digit of a 44-digit barcode.

    For bank boletos: mod-11 check digit at position 4.
    For convenio boletos: not yet implemented (returns None).

    Returns True if valid, False if invalid, None if cannot be validated.
    """
    barcode = linha_digitavel_to_barcode(code)
    if barcode is None:
        return None

    if _is_convenio(barcode):
        # Convenio check digit validation varies by value type indicator
        # (mod-10 for types 6/8, mod-11 for types 7/9) — not implemented yet
        return None

    # Bank boleto: mod-11 check digit at position 4
    check_digit = int(barcode[4])

    payload = barcode[:4] + barcode[5:]  # skip position 4
    weights = [2, 3, 4, 5, 6, 7, 8, 9]
    total = 0
    for i, digit in enumerate(reversed(payload)):
        total += int(digit) * weights[i % len(weights)]

    remainder = total % 11
    expected = 11 - remainder
    if expected in (0, 10, 11):
        expected = 1

    return check_digit == expected
