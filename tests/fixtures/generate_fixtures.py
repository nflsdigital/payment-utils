"""One-time script to generate test barcode images for scan module tests."""

import barcode
from barcode.writer import ImageWriter
from PIL import Image

FIXTURES_DIR = "tests/fixtures"

# A known 44-digit bank boleto barcode (Bradesco, R$ 123.45, due 2026-03-29)
BANK_BARCODE_44 = "2379" + "1" + "1400" + "0000012345" + "3" * 25


def main():
    # Generate ITF barcode image (boletos use Interleaved 2 of 5)
    itf = barcode.get("itf", BANK_BARCODE_44, writer=ImageWriter())
    filepath = itf.save(f"{FIXTURES_DIR}/barcode_bank")  # saves as .png
    print(f"Saved: {filepath}")

    # Generate a 90-degree rotated version
    img = Image.open(filepath)
    rotated = img.rotate(90, expand=True)
    rotated_path = f"{FIXTURES_DIR}/barcode_rotated.png"
    rotated.save(rotated_path)
    print(f"Saved: {rotated_path}")


if __name__ == "__main__":
    main()
