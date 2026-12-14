from io import BytesIO

from fastapi import HTTPException, Request
from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


async def read_upload(request: Request) -> tuple[str, bytes]:
    image_format = FORMATS.get(request.headers.get("content-type", "").lower())
    if image_format is None:
        raise HTTPException(415, "Choisissez une photo JPEG, PNG ou WebP.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "La photo ne doit pas dépasser 5 Mo.")
        content.extend(chunk)
    return image_format, bytes(content)


def normalize_photo(image_format: str, content: bytes) -> bytes:
    try:
        with Image.open(BytesIO(content), formats=[image_format]) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS or getattr(source, "n_frames", 1) != 1:
                raise ValueError("Image exceeds supported dimensions or frame count")
            image = ImageOps.exif_transpose(source)
            image.thumbnail((480, 480))
            # A fresh RGB image drops EXIF and any other uploaded metadata.
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", image.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            output = BytesIO()
            rgb.save(output, format="JPEG", quality=88)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Photo invalide. Choisissez une image fixe de 16 mégapixels maximum.") from None
