import io

from anyio import to_thread
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from backend.domain.errors import FieldValidationError
from backend.domain.maintenance import MAX_MAINTENANCE_PHOTO_BYTES
from backend.domain.ports import PhotoProcessor

register_heif_opener()  # lets Pillow open HEIC/HEIF (iPhone photos)

PHOTO_FIELD = "photo"
MAX_PHOTO_BYTES = MAX_MAINTENANCE_PHOTO_BYTES
# A 48 MP phone camera fits; more than this would need over 150 MB of memory to decode.
MAX_PHOTO_PIXELS = 50_000_000
MAX_PHOTO_SIDE = 1600
JPEG_QUALITY = 82
ACCEPTED_FORMATS = (
    "JPEG",
    "PNG",
    "HEIF",
)  # as Pillow names them; found by content, not by extension

TOO_HEAVY_MESSAGE = "La foto pesa más de 10 MB"
UNSUPPORTED_FORMAT_MESSAGE = "Solo se aceptan fotos JPEG, PNG o HEIC"
TOO_MANY_PIXELS_MESSAGE = "La foto tiene demasiados píxeles; reduce su resolución"
UNREADABLE_MESSAGE = "No se pudo leer la foto; intenta con otra"


class PillowPhotoProcessor(PhotoProcessor):
    """JPEG, PNG or HEIC in; a JPEG of at most 1600 px, upright and without metadata, out.

    The type is the one Pillow detects from the content (magic bytes), whatever the file name or the
    Content-Type say. EXIF (GPS location, camera, date) is dropped: the output is built from the pixels.
    """

    async def to_jpeg(self, content: bytes) -> bytes:
        if len(content) > MAX_PHOTO_BYTES:
            raise FieldValidationError(PHOTO_FIELD, TOO_HEAVY_MESSAGE)
        return await to_thread.run_sync(self._convert, content)

    def _convert(self, content: bytes) -> bytes:
        try:
            with Image.open(io.BytesIO(content), formats=ACCEPTED_FORMATS) as image:
                if image.width * image.height > MAX_PHOTO_PIXELS:
                    raise FieldValidationError(PHOTO_FIELD, TOO_MANY_PIXELS_MESSAGE)
                # The JPEG decoder can shrink while decoding, which saves memory and time.
                image.draft("RGB", (MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
                image.load()
                upright = ImageOps.exif_transpose(image)
                rgb = _to_srgb(_flatten_on_white(upright), upright.info.get("icc_profile"))
        except FieldValidationError:
            raise
        except UnidentifiedImageError:
            raise FieldValidationError(PHOTO_FIELD, UNSUPPORTED_FORMAT_MESSAGE) from None
        except OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError:
            raise FieldValidationError(PHOTO_FIELD, UNREADABLE_MESSAGE) from None
        rgb.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE), Image.Resampling.LANCZOS)  # never enlarges
        output = io.BytesIO()
        rgb.save(output, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return output.getvalue()


def _flatten_on_white(image: Image.Image) -> Image.Image:
    """RGB without transparency: a transparent PNG is laid over a white background."""
    has_transparency = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
    if not has_transparency:
        return image.convert("RGB")
    rgba = image.convert("RGBA")
    background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    return Image.alpha_composite(background, rgba).convert("RGB")


_SRGB_PROFILE = ImageCms.createProfile("sRGB")


def _to_srgb(image: Image.Image, icc_profile: bytes | None) -> Image.Image:
    """The RGB image in sRGB: a wide gamut profile (iPhone photos are Display P3) is applied before it is dropped."""
    if not icc_profile:
        return image
    try:
        converted = ImageCms.profileToProfile(
            image,
            ImageCms.ImageCmsProfile(io.BytesIO(icc_profile)),
            _SRGB_PROFILE,
            outputMode="RGB",
        )
    except ImageCms.PyCMSError, OSError:
        return image
    return converted if converted is not None else image
