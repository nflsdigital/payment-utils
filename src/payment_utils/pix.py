"""PIX key format validation utilities."""

import re

# CPF: 11 digits
_CPF_PATTERN = re.compile(r"^\d{11}$")
# CNPJ: 14 digits
_CNPJ_PATTERN = re.compile(r"^\d{14}$")
# Phone: +55, two-digit DDD, then either an 11-digit-total mobile
# (9 + 8 digits) or a 10-digit-total landline (first digit 2-5).
# A "+55 DD 9NNNNNNN" 8-digit subscriber starting with 9 is the pre-2013
# mobile format — still common in WhatsApp JIDs but never a valid DICT
# key (Inter rejects it with DCT29), so it must not validate.
_PHONE_PATTERN = re.compile(r"^\+55\d{2}(?:9\d{8}|[2-5]\d{7})$")
# Email: basic validation
_EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
# EVP (random key): UUID v4 format
_EVP_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _validate_cpf_digits(cpf: str) -> bool:
    """Validate CPF check digits (positions 9 and 10)."""
    if len(set(cpf)) == 1:
        return False  # reject all-same-digit CPFs (e.g., 111.111.111-11)

    # First check digit
    total = sum(int(cpf[i]) * (10 - i) for i in range(9))
    remainder = total % 11
    first = 0 if remainder < 2 else 11 - remainder
    if int(cpf[9]) != first:
        return False

    # Second check digit
    total = sum(int(cpf[i]) * (11 - i) for i in range(10))
    remainder = total % 11
    second = 0 if remainder < 2 else 11 - remainder
    return int(cpf[10]) == second


def _validate_cnpj_digits(cnpj: str) -> bool:
    """Validate CNPJ check digits (positions 12 and 13)."""
    if len(set(cnpj)) == 1:
        return False

    weights_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    total = sum(int(cnpj[i]) * weights_1[i] for i in range(12))
    remainder = total % 11
    first = 0 if remainder < 2 else 11 - remainder
    if int(cnpj[12]) != first:
        return False

    weights_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    total = sum(int(cnpj[i]) * weights_2[i] for i in range(13))
    remainder = total % 11
    second = 0 if remainder < 2 else 11 - remainder
    return int(cnpj[13]) == second


def validate_key(key: str) -> dict:
    """Validate a PIX key and return its type and validity.

    Returns a dict with:
        valid (bool): whether the key format is valid
        type (str|None): "cpf", "cnpj", "phone", "email", "evp", or None
        normalized (str|None): the key in normalized form, or None if invalid
    """
    if not key or not isinstance(key, str):
        return {"valid": False, "type": None, "normalized": None}

    stripped = key.strip()

    # Strip common formatting from CPF/CNPJ
    digits_only = re.sub(r"[.\-/]", "", stripped)

    # CPF: 11 digits (may be formatted as 123.456.789-01)
    if _CPF_PATTERN.match(digits_only) and len(stripped) in (11, 14):
        valid = _validate_cpf_digits(digits_only)
        return {"valid": valid, "type": "cpf", "normalized": digits_only if valid else None}

    # CNPJ: 14 digits (may be formatted as 12.345.678/0001-90)
    if _CNPJ_PATTERN.match(digits_only) and len(stripped) in (14, 18):
        valid = _validate_cnpj_digits(digits_only)
        return {"valid": valid, "type": "cnpj", "normalized": digits_only if valid else None}

    # Phone: +55 followed by DDD + number
    if _PHONE_PATTERN.match(stripped):
        return {"valid": True, "type": "phone", "normalized": stripped}

    # Email
    if _EMAIL_PATTERN.match(stripped):
        return {"valid": True, "type": "email", "normalized": stripped.lower()}

    # EVP (random UUID key)
    if _EVP_PATTERN.match(stripped):
        return {"valid": True, "type": "evp", "normalized": stripped.lower()}

    return {"valid": False, "type": None, "normalized": None}
