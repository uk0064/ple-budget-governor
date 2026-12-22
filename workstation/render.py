"""Page pictures for the model: a PDF page or an image file as a JPEG of bounded size."""

import os

MAX_SCALE = 300 / 72  # no PDF page is drawn at more than 300 dpi
JPEG_QUALITY = 70  # drawings stay legible; a sheet is a few hundred kB instead of over a MB as PNG
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".tif", ".tiff")


def _pdf_page(path: str, page: int, max_px: int):
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(path)
    try:
        pages = len(doc)
        if not 1 <= page <= pages:
            return None, pages
        p = doc[page - 1]
        try:
            width, height = p.get_size()
            scale = min(max_px / max(width, height, 1), MAX_SCALE)
            return p.render(scale=scale).to_pil(), pages
        finally:
            p.close()
    finally:
        doc.close()


def _image_page(path: str, page: int, max_px: int):
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        pages = getattr(im, "n_frames", 1)
        if not 1 <= page <= pages:
            return None, pages
        im.seek(page - 1)
        image = ImageOps.exif_transpose(im.copy())
    image.thumbnail((max_px, max_px))
    return image, pages


def render_page(path: str, page: int, out: str, max_px: int = 1600) -> dict:
    """Writes page `page` (from 1) of the PDF or image at `path` to `out` as a JPEG whose long side is at most
    `max_px`, and returns its size and the file's page count."""
    ext = os.path.splitext(path.lower())[1]
    if ext != ".pdf" and ext not in IMAGE_EXTS:
        return {"error": f"no pages to show in a {ext or 'file without an extension'}"}
    image, pages = (_pdf_page if ext == ".pdf" else _image_page)(path, page, max_px)
    if image is None:
        return {"error": f"page {page} is out of range: the file has {pages} pages", "pages": pages}
    image.convert("RGB").save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return {"page": page, "pages": pages, "width": image.width, "height": image.height, "error": ""}
