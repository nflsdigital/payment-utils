"""Boleto scanning: read the barcode from a picture or from a PDF.

Requires the [image] optional dependencies:
    pip install payment-utils[image]

A PDF is read in two steps. First the text: most boleto PDFs issued by banks
and billing systems carry the typed line (linha digitável) as real text, and
a line is accepted only when its check digits are right. If the text has no
valid line (a scanned paper boleto, for instance) each page is rendered to a
picture and the barcode is decoded as for a photo.
"""

import re
from dataclasses import dataclass
from typing import Optional

from payment_utils.boleto import linha_digitavel_to_barcode, validate_check_digit
from payment_utils.currency import normalize_barcode

try:
    import numpy as np
    import cv2
    from pyzbar.pyzbar import decode as _pyzbar_decode
except ImportError:
    np = None  # type: ignore[assignment]
    cv2 = None  # type: ignore[assignment]
    _pyzbar_decode = None  # type: ignore[assignment]

try:
    import pypdfium2 as _pdfium
except ImportError:
    _pdfium = None  # type: ignore[assignment]

#: Pages read from one PDF. A boleto attached to a long invoice is usually
#: on the first or the last page; ten covers both without rendering a book.
MAX_PDF_PAGES = 10
#: 72 dpi x 3 = 216 dpi, enough for the narrowest bars of a boleto barcode.
_RENDER_SCALE = 3

_SEP = r"[ \t\r\n]+"
_LINE_PATTERNS = [
    # bank boleto, typed line: 5.5 5.6 5.6 1 14
    re.compile(
        r"(?<![\d.])\d{5}\.?\d{5}" + _SEP + r"\d{5}\.?\d{6}" + _SEP + r"\d{5}\.?\d{6}"
        + _SEP + r"\d" + _SEP + r"\d{14}(?!\d)"
    ),
    # utility/tax bill, typed line: four blocks of 11 digits + check digit
    re.compile(r"(?<![\d-])(?:8\d{10}[- ]?\d)(?:" + _SEP + r"\d{11}[- ]?\d){3}(?!\d)"),
    # either one written as a single run of digits, or the bare barcode number
    re.compile(r"(?<!\d)\d{47,48}(?!\d)"),
    re.compile(r"(?<!\d)\d{44}(?!\d)"),
]


class PdfPasswordProtected(Exception):
    """The PDF is encrypted and cannot be opened without its password."""


class MultipleBoletos(Exception):
    """The PDF holds more than one distinct boleto; we will not pick one."""

    def __init__(self, count: int) -> None:
        super().__init__(f"{count} different boletos found in the PDF")
        self.count = count


@dataclass
class ScanResult:
    """Result of a successful barcode scan."""

    barcode: str


def scan_barcode(image_bytes: bytes) -> Optional[ScanResult]:
    """Decode a boleto barcode from raw image bytes.

    Tries the original orientation first, then rotates 90 degrees clockwise
    as a fallback (common for photos taken in portrait mode).

    Returns a ScanResult with the normalized barcode string, or None if no
    valid barcode was found.
    """
    if cv2 is None or _pyzbar_decode is None:
        raise RuntimeError(
            "Image scanning requires the [image] extras: "
            "pip install payment-utils[image]"
        )

    if not image_bytes:
        return None

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        return None

    barcodes = _pyzbar_decode(image)
    if not barcodes:
        rotated = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        barcodes = _pyzbar_decode(rotated)

    if not barcodes:
        return None

    raw = barcodes[0].data.decode("utf-8")
    normalized = normalize_barcode(raw)

    if len(normalized) not in (44, 47, 48):
        return None

    return ScanResult(barcode=normalized)


def _decode_array(image) -> list[str]:
    """Valid boleto codes pyzbar finds in an image array, rotation included."""
    barcodes = _pyzbar_decode(image)
    if not barcodes:
        barcodes = _pyzbar_decode(cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE))
    found = []
    for item in barcodes:
        digits = normalize_barcode(item.data.decode("utf-8", errors="ignore"))
        if len(digits) == 44:
            found.append(digits)
    return found


def is_pdf(data: bytes) -> bool:
    """True when the bytes are a PDF (the marker may follow a few stray bytes)."""
    return b"%PDF-" in (data or b"")[:1024]


def _mod10(digits: str) -> int:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        product = int(ch) * (2 if i % 2 == 0 else 1)
        total += product // 10 + product % 10
    return (10 - total % 10) % 10


def _mod11_utility(digits: str) -> int:
    total = sum(int(ch) * (2 + i % 8) for i, ch in enumerate(reversed(digits)))
    rest = total % 11
    return 0 if rest in (0, 1) else 11 - rest


def _canonical(digits: str) -> Optional[str]:
    """The 44-digit barcode for a candidate, or None unless every check digit holds."""
    if len(digits) == 47:
        fields = (digits[0:9], digits[10:20], digits[21:31])
        checks = (digits[9], digits[20], digits[31])
        if any(_mod10(f) != int(c) for f, c in zip(fields, checks)):
            return None
        barcode = linha_digitavel_to_barcode(digits)
        return barcode if barcode and validate_check_digit(barcode) else None

    if len(digits) == 48:
        if digits[0] != "8" or digits[2] not in "6789":
            return None
        block_check = _mod10 if digits[2] in "67" else _mod11_utility
        blocks = [digits[i : i + 12] for i in range(0, 48, 12)]
        if any(block_check(b[:11]) != int(b[11]) for b in blocks):
            return None
        barcode = "".join(b[:11] for b in blocks)
    elif len(digits) == 44:
        barcode = digits
    else:
        return None

    if barcode[0] == "8":
        if barcode[2] not in "6789":
            return None
        general = _mod10 if barcode[2] in "67" else _mod11_utility
        return barcode if general(barcode[:3] + barcode[4:]) == int(barcode[3]) else None
    return barcode if validate_check_digit(barcode) else None


def find_boleto_codes(text: str) -> list[str]:
    """Distinct valid boletos (as 44-digit barcodes) written in a text."""
    found: list[str] = []
    for pattern in _LINE_PATTERNS:
        for match in pattern.finditer(text or ""):
            barcode = _canonical(re.sub(r"\D", "", match.group(0)))
            if barcode and barcode not in found:
                found.append(barcode)
    return found


def _one(found: list[str]) -> Optional[ScanResult]:
    if len(found) > 1:
        raise MultipleBoletos(len(found))
    return ScanResult(barcode=found[0]) if found else None


def scan_pdf(pdf_bytes: bytes, max_pages: int = MAX_PDF_PAGES) -> Optional[ScanResult]:
    """Find the boleto in a PDF. The result is always the 44-digit barcode.

    Returns None when the PDF holds no readable boleto (or is not a readable
    PDF). Raises PdfPasswordProtected for an encrypted file and
    MultipleBoletos when more than one distinct boleto is found.
    """
    if _pdfium is None:
        raise RuntimeError(
            "PDF scanning requires the [image] extras: pip install payment-utils[image]"
        )

    try:
        document = _pdfium.PdfDocument(pdf_bytes)
    except _pdfium.PdfiumError as exc:
        if getattr(exc, "err_code", None) == 4 or "password" in str(exc).lower():
            raise PdfPasswordProtected() from exc
        return None

    try:
        pages = range(min(len(document), max_pages))

        found: list[str] = []
        for index in pages:
            page = document[index]
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_bounded()
            finally:
                textpage.close()
                page.close()
            for barcode in find_boleto_codes(text):
                if barcode not in found:
                    found.append(barcode)
        if found:
            return _one(found)

        if cv2 is None or _pyzbar_decode is None:
            return None
        for index in pages:
            page = document[index]
            try:
                bitmap = page.render(scale=_RENDER_SCALE, grayscale=True)
                try:
                    image = np.ascontiguousarray(bitmap.to_numpy()).copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
            if image.ndim == 3 and image.shape[2] == 1:
                image = image[:, :, 0]
            for barcode in _decode_array(image):
                if _canonical(barcode) and barcode not in found:
                    found.append(barcode)
        return _one(found)
    finally:
        document.close()


def scan_document(data: bytes) -> Optional[ScanResult]:
    """Scan a boleto from whatever was sent: a PDF or a picture."""
    if is_pdf(data):
        return scan_pdf(data)
    return scan_barcode(data)
