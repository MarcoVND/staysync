"""Builds image files in memory for the photo tests."""

import io

from PIL import Image
from pillow_heif import register_heif_opener

register_heif_opener()

ORIENTATION_TAG = 0x0112
GPS_TAG = 0x8825


def image_bytes(
    image_format: str,
    size: tuple[int, int] = (200, 100),
    mode: str = "RGB",
    color: object = (200, 30, 30),
    **save_options: object,
) -> bytes:
    output = io.BytesIO()
    Image.new(mode, size, color).save(output, format=image_format, **save_options)  # type: ignore[arg-type]
    return output.getvalue()


def jpeg_with_gps_and_orientation(size: tuple[int, int], orientation: int) -> bytes:
    """A JPEG whose pixels are `size` but that says «rotate me» (EXIF orientation) and carries a GPS block."""
    exif = Image.Exif()
    exif[ORIENTATION_TAG] = orientation
    exif[0x010F] = "CameraMaker"
    exif.get_ifd(GPS_TAG)[2] = (19.0, 25.0, 0.0)
    exif.get_ifd(GPS_TAG)[1] = "N"
    return image_bytes("JPEG", size, exif=exif)
