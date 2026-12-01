"""Encode the in-document service covers without changing published image files."""
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageOps


@lru_cache(maxsize=2)
def compact_inline_cover(source, baseline, quality, crop=None):
    with Image.open(baseline) as previous:
        if previous.format != 'AVIF' or previous.width != 768:
            raise ValueError('Expected the reviewed 768px landing cover')
        size = previous.size
    with Image.open(source) as original:
        pixels = ImageOps.exif_transpose(original).convert('RGB')
    if crop:
        left, top, right, bottom = crop
        if not (0 <= left < right <= pixels.width and 0 <= top < bottom <= pixels.height):
            raise ValueError('Landing cover crop exceeds the source image')
        pixels = pixels.crop(crop)
    if size[0] > pixels.width or size[1] > pixels.height:
        raise ValueError('Landing cover must not upscale the source image')
    pixels = pixels.resize(size, Image.Resampling.LANCZOS)
    buffer = BytesIO()
    pixels.save(buffer, 'AVIF', quality=quality, speed=1, max_threads=1)
    candidate = buffer.getvalue()
    # Preserve the previously reviewed bytes if a build's encoder gives no savings.
    original_bytes = baseline.read_bytes()
    return candidate if len(candidate) < len(original_bytes) else original_bytes
