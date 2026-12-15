"""Build small PDFs for the scan tests, with no PDF-writing dependency."""

from __future__ import annotations

from io import BytesIO

BANK_44 = "03395988500000666539201493990000372830030102"  # R$ 666,53
WATER_44 = "82670000000653301602023123106000000002830894"  # R$ 65,33
OTHER_BANK_44 = "23791140000000123453333333333333333333333333"


def _mod10(digits: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        product = int(ch) * (2 if i % 2 == 0 else 1)
        total += product // 10 + product % 10
    return str((10 - total % 10) % 10)


def bank_line(barcode: str, dotted: bool = True) -> str:
    """Typed line (47 digits) for a 44-digit bank barcode."""
    free = barcode[19:]
    f1 = barcode[:4] + free[:5]
    f2 = free[5:15]
    f3 = free[15:25]
    f1, f2, f3 = f1 + _mod10(f1), f2 + _mod10(f2), f3 + _mod10(f3)
    if not dotted:
        return f1 + f2 + f3 + barcode[4] + barcode[5:19]
    return (
        f"{f1[:5]}.{f1[5:]} {f2[:5]}.{f2[5:]} {f3[:5]}.{f3[5:]} "
        f"{barcode[4]} {barcode[5:19]}"
    )


def utility_line(barcode: str) -> str:
    """Typed line (48 digits) for a 44-digit utility barcode (mod-10 blocks)."""
    blocks = [barcode[i : i + 11] for i in range(0, 44, 11)]
    return " ".join(f"{b}-{_mod10(b)}" for b in blocks)


def text_pdf(pages: list[list[str]]) -> bytes:
    """A PDF with one text line per entry, one list per page."""
    objects: list[bytes] = []
    kids = []
    font_id = 3
    next_id = 4
    page_objs: list[tuple[int, bytes]] = []
    for lines in pages:
        ops = ["BT", "/F1 11 Tf", "50 780 Td", "14 TL"]
        for line in lines:
            safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"({safe}) Tj T*")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        content_id, page_id = next_id, next_id + 1
        next_id += 2
        page_objs.append(
            (content_id, b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        )
        page_objs.append(
            (
                page_id,
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
                % (font_id, content_id),
            )
        )
        kids.append(page_id)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(
        b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (" ".join(f"{k} 0 R" for k in kids).encode(), len(kids))
    )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    numbered = list(enumerate(objects, start=1)) + page_objs

    out = BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = {}
    for num, body in numbered:
        offsets[num] = out.tell()
        out.write(b"%d 0 obj\n" % num + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n" % (len(numbered) + 1))
    out.write(b"0000000000 65535 f \n")
    for num in range(1, len(numbered) + 1):
        out.write(b"%010d 00000 n \n" % offsets[num])
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(numbered) + 1, xref))
    return out.getvalue()


def barcode_image(barcode_44: str):
    """PIL image of the boleto barcode on a white A4-ish page."""
    import barcode
    from barcode.writer import ImageWriter
    from PIL import Image

    buf = BytesIO()
    barcode.get("itf", barcode_44, writer=ImageWriter()).write(buf, options={"write_text": False})
    buf.seek(0)
    code = Image.open(buf).convert("RGB")
    page = Image.new("RGB", (1240, 1754), "white")
    code = code.resize((1000, 160))
    page.paste(code, (120, 1400))
    return page


def image_pdf(barcodes: list[str]) -> bytes:
    """A scanned-style PDF: one page per barcode, picture only, no text."""
    pages = [barcode_image(b) for b in barcodes]
    buf = BytesIO()
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=150)
    return buf.getvalue()
