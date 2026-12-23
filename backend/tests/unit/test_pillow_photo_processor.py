import io

import pytest
from PIL import Image

from backend.domain.errors import FieldValidationError
from backend.infrastructure.images.pillow_photo_processor import (
    MAX_PHOTO_BYTES,
    PillowPhotoProcessor,
)
from tests.unit.photo_helpers import (
    GPS_TAG,
    ORIENTATION_TAG,
    image_bytes,
    jpeg_with_gps_and_orientation,
)

TOO_HEAVY = "La foto pesa más de 10 MB"
UNSUPPORTED = "Solo se aceptan fotos JPEG, PNG o HEIC"


@pytest.fixture
def processor() -> PillowPhotoProcessor:
    return PillowPhotoProcessor()


def open_result(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image


async def rejection(processor: PillowPhotoProcessor, content: bytes) -> FieldValidationError:
    with pytest.raises(FieldValidationError) as caught:
        await processor.to_jpeg(content)
    return caught.value


async def test_a_large_jpeg_is_reduced_to_1600_px_on_its_longest_side(processor):
    result = open_result(await processor.to_jpeg(image_bytes("JPEG", (4000, 3000))))

    assert result.format == "JPEG"
    assert result.size == (1600, 1200)


async def test_a_tall_image_is_limited_on_its_height(processor):
    result = open_result(await processor.to_jpeg(image_bytes("PNG", (1000, 3200))))

    assert result.size == (500, 1600)


async def test_a_small_image_is_not_enlarged(processor):
    result = open_result(await processor.to_jpeg(image_bytes("JPEG", (320, 240))))

    assert result.size == (320, 240)


async def test_a_png_with_transparency_is_flattened_on_white(processor):
    transparent_png = image_bytes("PNG", (40, 40), mode="RGBA", color=(255, 0, 0, 0))

    result = open_result(await processor.to_jpeg(transparent_png))

    assert result.mode == "RGB"
    assert all(channel >= 250 for channel in result.getpixel((20, 20)))


async def test_a_palette_png_with_transparency_is_flattened_too(processor):
    palette = Image.new("P", (10, 10), 0)
    palette.putpalette([255, 0, 0] * 256)
    output = io.BytesIO()
    palette.save(output, format="PNG", transparency=0)

    result = open_result(await processor.to_jpeg(output.getvalue()))

    assert all(channel >= 250 for channel in result.getpixel((5, 5)))


async def test_an_opaque_png_keeps_its_colors(processor):
    result = open_result(await processor.to_jpeg(image_bytes("PNG", (40, 40), color=(0, 0, 255))))

    red, green, blue = result.getpixel((20, 20))
    assert blue > 200 and red < 40 and green < 40


async def test_a_heic_is_converted_to_jpeg(processor):
    result = open_result(await processor.to_jpeg(image_bytes("HEIF", (800, 600))))

    assert result.format == "JPEG"
    assert result.size == (800, 600)


async def test_a_large_heic_is_reduced(processor):
    result = open_result(await processor.to_jpeg(image_bytes("HEIF", (3200, 2400))))

    assert result.size == (1600, 1200)


async def test_the_exif_orientation_is_applied(processor):
    # 200x100 pixels with orientation 6 («rotate 90° clockwise to see it upright») is a 100x200 photo.
    result = open_result(await processor.to_jpeg(jpeg_with_gps_and_orientation((200, 100), 6)))

    assert result.size == (100, 200)


async def test_the_metadata_is_removed(processor):
    original = jpeg_with_gps_and_orientation((200, 100), 6)
    assert (
        Image.open(io.BytesIO(original)).getexif().get_ifd(GPS_TAG)
    )  # the test file does carry GPS

    result = open_result(await processor.to_jpeg(original))

    exif = result.getexif()
    assert len(exif) == 0
    assert ORIENTATION_TAG not in exif
    assert not exif.get_ifd(GPS_TAG)
    assert b"CameraMaker" not in await processor.to_jpeg(original)


async def test_a_wide_gamut_profile_is_converted_to_srgb_and_dropped(processor):
    from PIL import ImageCms

    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
    with_profile = image_bytes("JPEG", (50, 50), icc_profile=profile)

    result = open_result(await processor.to_jpeg(with_profile))

    assert "icc_profile" not in result.info


async def test_an_invalid_icc_profile_does_not_break_the_conversion(processor):
    broken = image_bytes("JPEG", (50, 50), icc_profile=b"not a profile")

    result = open_result(await processor.to_jpeg(broken))

    assert result.size == (50, 50)


async def test_a_file_over_10_mb_is_rejected(processor):
    error = await rejection(processor, b"\xff\xd8\xff" + bytes(MAX_PHOTO_BYTES))

    assert (error.field, error.message) == ("photo", TOO_HEAVY)


async def test_a_file_of_exactly_10_mb_is_not_rejected_for_its_weight(processor):
    error = await rejection(processor, bytes(MAX_PHOTO_BYTES))

    assert error.message == UNSUPPORTED


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(image_bytes("GIF"), id="gif"),
        pytest.param(image_bytes("WEBP"), id="webp"),
        pytest.param(image_bytes("BMP"), id="bmp"),
        pytest.param(image_bytes("TIFF"), id="tiff"),
        pytest.param(b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n", id="pdf"),
        pytest.param(b"just some text pretending to be photo.jpg", id="text"),
        pytest.param(b"", id="empty"),
    ],
)
async def test_any_other_format_is_rejected_by_its_content(processor, content):
    error = await rejection(processor, content)

    assert (error.field, error.message) == ("photo", UNSUPPORTED)


async def test_a_truncated_photo_is_reported_as_unreadable(processor):
    truncated = image_bytes("JPEG", (400, 400))[:200]

    error = await rejection(processor, truncated)

    assert error.field == "photo"
    assert error.message in {"No se pudo leer la foto; intenta con otra", UNSUPPORTED}


async def test_an_image_with_too_many_pixels_is_rejected_before_decoding(processor):
    # 60 MP of one color: a few KB of PNG that would need ~180 MB of memory to decode.
    huge = image_bytes("PNG", (10_000, 6_000), mode="1", color=1)
    assert len(huge) < MAX_PHOTO_BYTES

    error = await rejection(processor, huge)

    assert error.message == "La foto tiene demasiados píxeles; reduce su resolución"
