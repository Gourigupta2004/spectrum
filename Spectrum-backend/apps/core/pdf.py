"""A PDF from page images (Pillow), with no PDF library: one JPEG per page."""

import io


def write_pdf(pages, target, dpi: int = 150, quality: int = 85) -> int:
    """
    Writes the pages to `target` (a binary file) as a PDF, one JPEG per page
    (sized from the image at `dpi`), page by page, closing each page image
    once written so a long document never sits in memory at once.
    Returns the number of pages.
    """
    offsets: dict[int, int] = {}
    position = 0

    def write(data: bytes):
        nonlocal position
        target.write(data)
        position += len(data)

    def obj(number: int, body: bytes, stream: bytes | None = None):
        offsets[number] = position
        write(f"{number} 0 obj\n".encode() + body)
        if stream is not None:
            write(b"\nstream\n" + stream + b"\nendstream")
        write(b"\nendobj\n")

    write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = []
    for index, page in enumerate(pages):
        # Each page as big as its image at `dpi`.
        page_w, page_h = page.width / dpi * 72, page.height / dpi * 72
        buffer = io.BytesIO()
        page.save(buffer, "JPEG", quality=quality, dpi=(dpi, dpi), optimize=True)
        jpeg = buffer.getvalue()
        page_no, image_no, content_no = 3 + 3 * index, 4 + 3 * index, 5 + 3 * index
        kids.append(page_no)
        content = f"q {page_w:.2f} 0 0 {page_h:.2f} 0 0 cm /Im0 Do Q".encode()
        obj(page_no, (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_w:.2f} {page_h:.2f}] "
                      f"/Resources << /XObject << /Im0 {image_no} 0 R >> >> /Contents {content_no} 0 R >>").encode())
        obj(image_no, (f"<< /Type /XObject /Subtype /Image /Width {page.width} /Height {page.height} "
                       f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg)} >>"
                       ).encode(), jpeg)
        obj(content_no, f"<< /Length {len(content)} >>".encode(), content)
        page.close()
    kid_refs = " ".join(f"{k} 0 R" for k in kids)
    obj(2, f"<< /Type /Pages /Kids [{kid_refs}] /Count {len(kids)} >>".encode())
    xref = position
    count = max(offsets) + 1
    lines = [f"xref\n0 {count}\n", "0000000000 65535 f \n"]
    lines += [f"{offsets.get(n, 0):010d} 00000 n \n" for n in range(1, count)]
    write("".join(lines).encode())
    write(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return len(kids)
