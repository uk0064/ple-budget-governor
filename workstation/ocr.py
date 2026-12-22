"""Optical character recognition (RapidOCR). Text read this way is inferred, never confirmed."""

import io

PREFIX = "[OCR, inferred] "
MAX_PIXELS_SIDE = 4_000  # a large sheet is scaled down so that its long side fits
_engine = None


def engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    return _engine


def ocr_png(png: bytes) -> list[tuple[str, float]]:
    """Text lines read from an image, top to bottom and left to right, with their confidence."""
    result, _ = engine()(png)
    lines = []
    for box, text, score in result or []:
        top = min(p[1] for p in box)
        left = min(p[0] for p in box)
        lines.append((round(top / 12), left, str(text), float(score)))
    lines.sort()
    return [(text, score) for _, _, text, score in lines]


def text_of(lines: list[tuple[str, float]]) -> str:
    return PREFIX + "\n".join(text for text, _ in lines)


def as_png(image) -> bytes:
    """A PIL image as PNG bytes, scaled down when its long side passes MAX_PIXELS_SIDE."""
    side = max(image.size)
    if side > MAX_PIXELS_SIDE:
        ratio = MAX_PIXELS_SIDE / side
        image = image.resize((max(1, int(image.width * ratio)), max(1, int(image.height * ratio))))
    out = io.BytesIO()
    image.convert("RGB").save(out, "PNG")
    return out.getvalue()


def digest_image(path: str, d: dict) -> None:
    from PIL import Image

    with Image.open(path) as image:
        png = as_png(image)
    d["parts"] = [{"id": "p1", "title": "image", "text": text_of(ocr_png(png)), "source": "ocr"}]
    d["quality"].update(pages=1, pages_read=1, ocr=["p1"])
