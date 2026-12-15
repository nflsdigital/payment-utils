"""
payment-utils: Brazilian payment data parsing and validation.

This package can be used in two ways:

1. As a Python library — install via pip and import directly:
       from payment_utils.boleto import extract_due_date, extract_amount
       from payment_utils.currency import parse, format_brl
       from payment_utils.pix import validate_key

2. As a standalone API service — run with uvicorn:
       uvicorn payment_utils.main:app --host 0.0.0.0 --port 8000

The library modules use only the Python standard library. The API service
and image scanning need the `server` and `image` extras.
"""

from .boleto import (
    extract_amount,
    extract_due_date,
    identify,
    linha_digitavel_to_barcode,
    validate_check_digit,
)
from .currency import format_brl, normalize_barcode, parse, quantize
from .pix import validate_key

try:
    from .scan import ScanResult, scan_barcode
except ImportError:
    pass

__version__ = "1.4.0"

__all__ = [
    # Boleto
    "linha_digitavel_to_barcode",
    "extract_due_date",
    "extract_amount",
    "identify",
    "validate_check_digit",
    # Currency
    "parse",
    "quantize",
    "format_brl",
    "normalize_barcode",
    # PIX
    "validate_key",
    # Scan (requires [image] extras)
    "scan_barcode",
    "ScanResult",
]
