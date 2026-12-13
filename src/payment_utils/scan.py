"""Barcode image scanning — extract barcode digits from an image.

Requires the [image] optional dependencies:
    pip install payment-utils[image]
"""

from dataclasses import dataclass
from typing import Optional

from payment_utils.currency import normalize_barcode

try:
    import numpy as np
    import cv2
    from pyzbar.pyzbar import decode as _pyzbar_decode
except ImportError:
    np = None  # type: ignore[assignment]
    cv2 = None  # type: ignore[assignment]
    _pyzbar_decode = None  # type: ignore[assignment]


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
